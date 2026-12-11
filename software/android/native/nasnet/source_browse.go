package nasnet

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"path"
	"strings"
	"sync"
	"time"

	"github.com/hirochachacha/go-smb2"
)

// Source browsing uses an independent Share handle on the already-authenticated
// app session. It never changes the foreground browser's mounted share.
const sourceListLimit = 500

type sourceShareState struct {
	fs      *smb2.Share
	cancel  context.CancelFunc
	cleanup *smb2.Share
}

var sourceShares = map[string]*sourceShareState{} // protected by filesMu
var sourceCancels sync.Map                        // token -> context.CancelFunc; lets Stop cancel before waiting for filesMu.
var sourceRevoked sync.Map                        // token -> bool; tokens are never reused.
const sourceSessionLimit = 8

var sourceBrowseMu sync.Mutex
var sourceDirPages = map[string]*sourceDirCursor{}

type sourceDirCursor struct {
	file       *smb2.File
	nextOffset int64
	pending    []os.FileInfo
	lastUsed   time.Time
}

func SourceStart(shareName string) (string, error) {
	if strings.TrimSpace(shareName) == "" || strings.ContainsAny(shareName, "/\\\x00") {
		return "", errors.New("Tên thư mục chia sẻ không hợp lệ")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	if err := lockConnection(ctx); err != nil {
		return "", errors.New("NAS đang bận xử lý thao tác khác. Hãy thử lại sau.")
	}
	defer filesMu.Unlock()
	if session == nil {
		return "", errors.New("Chưa kết nối SMB")
	}
	if len(sourceShares) >= sourceSessionLimit {
		return "", errors.New("Đang duyệt nhiều thư mục nguồn; hãy đóng một thư mục trước")
	}
	fs, err := session.WithContext(ctx).Mount(shareName)
	if err != nil {
		return "", err
	}
	lifetime, stop := context.WithCancel(context.Background())
	activeFS := fs.WithContext(lifetime)
	id, err := randomToken()
	if err != nil {
		stop()
		_ = fs.Umount()
		return "", err
	}
	sourceShares[id] = &sourceShareState{fs: activeFS, cancel: stop, cleanup: fs}
	sourceCancels.Store(id, context.CancelFunc(stop))
	return id, nil
}

// SourceList returns at most 500 directory entries. `truncated` indicates that
// additional entries exist; directory paths stay relative to the selected share.
func SourceList(id, requestedPath string, offset int64, requestedLimit int) (string, error) {
	if _, revoked := sourceRevoked.Load(id); revoked {
		return "", errors.New("Phiên duyệt thư mục đã dừng")
	}
	if offset < 0 {
		return "", errors.New("Vị trí trang nguồn không hợp lệ")
	}
	limit := requestedLimit
	if limit <= 0 || limit > sourceListLimit {
		limit = sourceListLimit
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := lockFilesRead(ctx); err != nil {
		return "", errors.New("NAS đang bận xử lý thao tác khác. Hãy thử lại sau.")
	}
	defer filesMu.RUnlock()
	state := sourceShares[id]
	if state == nil || session == nil {
		return "", errors.New("Phiên duyệt thư mục đã hết hạn; kết nối lại NAS")
	}
	if _, revoked := sourceRevoked.Load(id); revoked {
		return "", errors.New("Phiên duyệt thư mục đã dừng")
	}
	stopOnTimeout := context.AfterFunc(ctx, state.cancel)
	defer stopOnTimeout()
	fs := state.fs
	p, err := cleanPath(requestedPath, true)
	if err != nil {
		return "", err
	}
	if err = rejectSourceReparseAncestors(fs.WithContext(ctx), p); err != nil {
		return "", err
	}
	cursorKey := id + "\n" + p
	sourceBrowseMu.Lock()
	defer sourceBrowseMu.Unlock()
	cursor := sourceDirPages[cursorKey]
	if offset == 0 {
		if cursor != nil {
			_ = cursor.file.Close()
			delete(sourceDirPages, cursorKey)
		}
		dir, openErr := fs.Open(p)
		if openErr != nil {
			return "", openErr
		}
		cursor = &sourceDirCursor{file: dir, lastUsed: time.Now()}
		sourceDirPages[cursorKey] = cursor
		for len(sourceDirPages) > 32 {
			oldestKey := ""
			var oldest time.Time
			for key, candidate := range sourceDirPages {
				if key != cursorKey && (oldestKey == "" || candidate.lastUsed.Before(oldest)) {
					oldestKey, oldest = key, candidate.lastUsed
				}
			}
			if oldestKey == "" {
				break
			}
			_ = sourceDirPages[oldestKey].file.Close()
			delete(sourceDirPages, oldestKey)
		}
	} else if cursor == nil || cursor.nextOffset != offset {
		return "", errors.New("Trang thư mục đã hết hạn; tải lại thư mục")
	}
	cursor.lastUsed = time.Now()
	valid := make([]os.FileInfo, 0, limit+1)
	exhausted := false
	for len(valid) < limit+1 {
		if len(cursor.pending) > 0 {
			item := cursor.pending[0]
			cursor.pending = cursor.pending[1:]
			if sourceListable(item) {
				valid = append(valid, item)
			}
			continue
		}
		need := limit + 1 - len(valid)
		items, readErr := cursor.file.Readdir(need)
		for _, item := range items {
			if sourceListable(item) {
				valid = append(valid, item)
				if len(valid) > limit {
					cursor.pending = append(cursor.pending, item)
					valid = valid[:limit]
					break
				}
			}
		}
		if errors.Is(readErr, io.EOF) || len(items) < need {
			exhausted = true
			break
		}
		if readErr != nil {
			_ = cursor.file.Close()
			delete(sourceDirPages, cursorKey)
			return "", readErr
		}
	}
	truncated := len(valid) > limit || len(cursor.pending) > 0 || !exhausted
	if len(valid) > limit {
		cursor.pending = append(cursor.pending, valid[limit:]...)
		valid = valid[:limit]
	}
	entries := make([]map[string]any, 0, len(valid))
	for _, item := range valid {
		name := item.Name()
		entryPath := name
		if p != "" && p != "." {
			entryPath = p + "\\" + name
		}
		entries = append(entries, map[string]any{
			"name": name, "path": strings.ReplaceAll(entryPath, "\\", "/"),
			"directory": item.IsDir(), "size": item.Size(), "modified": item.ModTime().Unix(),
		})
	}
	cursor.nextOffset = offset + int64(len(entries))
	var next any
	if truncated {
		next = cursor.nextOffset
	} else {
		_ = cursor.file.Close()
		delete(sourceDirPages, cursorKey)
	}
	return encode(map[string]any{"entries": entries, "nextOffset": next, "truncated": truncated}), nil
}

func sourceListable(item os.FileInfo) bool {
	name := item.Name()
	return name != "." && name != ".." && !strings.EqualFold(name, ".mynas-metadata") &&
		!strings.ContainsAny(name, "/\\\x00") && item.Mode()&os.ModeSymlink == 0
}

func rejectSourceReparseAncestors(fs *smb2.Share, p string) error {
	if p == "" || p == "." {
		return nil
	}
	current := ""
	for _, component := range strings.Split(strings.ReplaceAll(p, "\\", "/"), "/") {
		if component == "" || component == "." || component == ".." {
			return errors.New("Đường dẫn nguồn không hợp lệ")
		}
		if current == "" {
			current = component
		} else {
			current += "\\" + component
		}
		info, err := fs.Stat(current)
		if err != nil {
			return err
		}
		if info.Mode()&os.ModeSymlink != 0 {
			return errors.New("Không duyệt liên kết hoặc tệp reparse")
		}
	}
	return nil
}

func SourceStop(id string) error {
	if _, exists := sourceCancels.Load(id); !exists {
		return nil
	}
	sourceRevoked.Store(id, true)
	mediaMu.Lock()
	for urlID, entry := range sourceMediaPaths {
		if entry.sessionID == id {
			delete(sourceMediaPaths, urlID)
		}
	}
	mediaMu.Unlock()
	if cancel, ok := sourceCancels.Load(id); ok {
		cancel.(context.CancelFunc)()
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	if lockConnection(ctx) != nil {
		return errors.New("NAS đang bận; hãy thử dừng duyệt thư mục lại")
	}
	defer filesMu.Unlock()
	state := sourceShares[id]
	if state != nil {
		state.cancel()
	}
	sourceBrowseMu.Lock()
	for key, cursor := range sourceDirPages {
		if strings.HasPrefix(key, id+"\n") {
			_ = cursor.file.Close()
			delete(sourceDirPages, key)
		}
	}
	sourceBrowseMu.Unlock()
	mediaMu.Lock()
	for urlID, entry := range sourceMediaPaths {
		if entry.sessionID == id {
			delete(sourceMediaPaths, urlID)
		}
	}
	var active []*activeMediaRequest
	for request := range mediaRequests {
		if request.sourceID == id {
			active = append(active, request)
		}
	}
	mediaMu.Unlock()
	for _, request := range active {
		request.cancel()
	}
	if state == nil {
		sourceCancels.Delete(id)
		sourceRevoked.Delete(id)
		return nil
	}
	unmount := func() error {
		cleanup, stop := context.WithTimeout(context.Background(), 5*time.Second)
		defer stop()
		return state.cleanup.WithContext(cleanup).Umount()
	}
	for _, request := range active {
		select {
		case <-request.done:
		case <-ctx.Done():
			return errors.New("Đang đóng xem trước; hãy thử dừng duyệt thư mục lại")
		}
	}
	if err := unmount(); err != nil {
		return errors.New("Chưa đóng được thư mục nguồn; hãy thử dừng lại")
	}
	delete(sourceShares, id)
	sourceCancels.Delete(id)
	sourceRevoked.Delete(id)
	return nil
}

// SourceMediaURL exposes a selected source-share file through the same bounded
// loopback/range server as primary-share previews, scoped to the source token.
func SourceMediaURL(id, requestedPath string) (string, error) {
	if _, revoked := sourceRevoked.Load(id); revoked {
		return "", errors.New("Phiên duyệt thư mục đã dừng")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	if err := lockFilesRead(ctx); err != nil {
		return "", errors.New("NAS đang bận xử lý thao tác khác. Hãy thử lại sau.")
	}
	defer filesMu.RUnlock()
	state := sourceShares[id]
	if state == nil || session == nil {
		return "", errors.New("Phiên duyệt thư mục đã hết hạn; kết nối lại NAS")
	}
	if _, revoked := sourceRevoked.Load(id); revoked {
		return "", errors.New("Phiên duyệt thư mục đã dừng")
	}
	fs := state.fs
	p, err := cleanPath(requestedPath, false)
	if err != nil {
		return "", err
	}
	if err = rejectSourceReparseAncestors(fs.WithContext(ctx), p); err != nil {
		return "", err
	}
	info, err := fs.WithContext(ctx).Stat(p)
	if err != nil || info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
		if err != nil {
			return "", err
		}
		return "", errors.New("Hãy chọn tệp ảnh hoặc video")
	}
	mediaMu.Lock()
	defer mediaMu.Unlock()
	if mediaServer == nil {
		token, err := randomToken()
		if err != nil {
			return "", err
		}
		listener, err := net.Listen("tcp4", "127.0.0.1:0")
		if err != nil {
			return "", err
		}
		mediaToken, mediaAddress = token, listener.Addr().String()
		mediaServer = &http.Server{Handler: http.HandlerFunc(serveMedia), ReadHeaderTimeout: 5 * time.Second,
			IdleTimeout: 15 * time.Second, MaxHeaderBytes: 8192, ErrorLog: log.New(io.Discard, "", 0)}
		server := mediaServer
		go server.Serve(listener)
	}
	urlID, err := randomToken()
	if err != nil {
		return "", err
	}
	sourceMediaPaths[urlID] = sourceMediaEntry{sessionID: id, path: p}
	sourceMediaOrder = append(sourceMediaOrder, urlID)
	for len(sourceMediaOrder) > 256 {
		delete(sourceMediaPaths, sourceMediaOrder[0])
		sourceMediaOrder = sourceMediaOrder[1:]
	}
	return "http://" + mediaAddress + "/" + mediaToken + "/" + urlID, nil
}

func SourceMetadata(id, requestedPath string) (string, error) {
	if _, revoked := sourceRevoked.Load(id); revoked {
		return "", errors.New("Phiên duyệt thư mục đã dừng")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	if err := lockFilesRead(ctx); err != nil {
		return "", errors.New("NAS đang bận xử lý thao tác khác. Hãy thử lại sau.")
	}
	defer filesMu.RUnlock()
	state := sourceShares[id]
	if state == nil || session == nil {
		return "", errors.New("Phiên duyệt thư mục đã hết hạn; kết nối lại NAS")
	}
	if _, revoked := sourceRevoked.Load(id); revoked {
		return "", errors.New("Phiên duyệt thư mục đã dừng")
	}
	fs := state.fs
	p, err := cleanPath(requestedPath, false)
	if err != nil {
		return "", err
	}
	if err = rejectSourceReparseAncestors(fs.WithContext(ctx), p); err != nil {
		return "", err
	}
	return readPortableMetadata(fs.WithContext(ctx), p)
}

// BackupMetadata reads the hidden portable record for a file in the currently
// mounted share. Missing records are reported as an empty JSON object.
func BackupMetadata(requestedPath string) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	if err := lockFilesRead(ctx); err != nil {
		return "", errors.New("NAS đang bận xử lý thao tác khác. Hãy thử lại sau.")
	}
	defer filesMu.RUnlock()
	if share == nil {
		return "", errors.New("Chưa chọn thư mục chia sẻ")
	}
	clean, err := cleanPath(requestedPath, false)
	if err != nil {
		return "", err
	}
	return readPortableMetadata(share.WithContext(ctx), clean)
}

func readPortableMetadata(fs *smb2.Share, clean string) (string, error) {
	normalized := strings.ReplaceAll(clean, "\\", "/")
	pathKey := sha256.Sum256([]byte(normalized))
	parent := path.Dir(normalized)
	metadataDir := path.Join(parent, ".mynas-metadata")
	metadataPath := path.Join(metadataDir, hex.EncodeToString(pathKey[:])+".json")
	info, err := fs.Stat(strings.ReplaceAll(metadataPath, "/", "\\"))
	if err != nil {
		if os.IsNotExist(normalizeBackupStatError(metadataPath, err)) {
			return "{}", nil
		}
		return "", err
	}
	if info.IsDir() || info.Size() > 64*1024 {
		return "", errors.New("Metadata sao lưu không hợp lệ")
	}
	data, err := fs.ReadFile(strings.ReplaceAll(metadataPath, "/", "\\"))
	if err != nil {
		return "", err
	}
	if len(data) > 64*1024 {
		return "", errors.New("Metadata sao lưu quá lớn")
	}
	var record portableBackupMetadata
	if json.Unmarshal(data, &record) != nil || record.Version != 1 || record.Path != normalized {
		return "{}", nil
	}
	encoded, err := json.Marshal(record)
	return string(encoded), err
}

// Called with filesMu held before the authenticated SMB session is logged off.
func closeSourceSharesLocked() {
	sourceBrowseMu.Lock()
	for key, cursor := range sourceDirPages {
		_ = cursor.file.Close()
		delete(sourceDirPages, key)
	}
	sourceBrowseMu.Unlock()
	for id, state := range sourceShares {
		delete(sourceShares, id)
		sourceCancels.Delete(id)
		sourceRevoked.Delete(id)
		state.cancel()
		cleanup, stop := context.WithTimeout(context.Background(), 5*time.Second)
		_ = state.cleanup.WithContext(cleanup).Umount()
		stop()
	}
}

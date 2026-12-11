package nasnet

import (
	"bufio"
	"context"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"io"
	"log"
	"mime"
	"net"
	"net/http"
	"path"
	"strings"
	"sync"
	"time"
)

var mediaMu sync.Mutex
var mediaServer *http.Server
var mediaAddress, mediaToken string
var mediaPaths = map[string]string{}
var sourceMediaPaths = map[string]sourceMediaEntry{}
var sourceMediaOrder []string
var mediaOrder []string
var mediaSlots = make(chan struct{}, 3)

type activeMediaRequest struct {
	path       string
	sourceID   string
	cancel     context.CancelFunc
	done       chan struct{}
	closeError error
}

type sourceMediaEntry struct{ sessionID, path string }

var mediaRequests = map[*activeMediaRequest]struct{}{}

// filesMu prevents new URLs/opens while the mutation revokes this subtree.
// Do not wait while holding mediaMu: handler cleanup needs that mutex too.
func revokeMediaPathLocked(ctx context.Context, p string) error {
	mediaMu.Lock()
	for id, name := range mediaPaths {
		if pathContains(p, name) {
			delete(mediaPaths, id)
		}
	}
	var pending []*activeMediaRequest
	for request := range mediaRequests {
		if pathContains(p, request.path) {
			pending = append(pending, request)
		}
	}
	mediaMu.Unlock()
	for _, request := range pending {
		request.cancel()
	}
	for _, request := range pending {
		select {
		case <-request.done:
			if request.closeError != nil {
				return errors.New("Chưa đóng được phiên xem trước. Kết nối lại NAS rồi thử xóa lại")
			}
		case <-ctx.Done():
			return errors.New("Chưa đóng được phiên xem trước. Kết nối lại NAS rồi thử xóa lại")
		}
	}
	return nil
}

const (
	mediaInitialReadAhead = 64 * 1024
	mediaGrowAfter        = 256 * 1024
	mediaMaxReadAhead     = 1 * 1024 * 1024
)

func randomToken() (string, error) {
	var value [24]byte
	if _, err := rand.Read(value[:]); err != nil {
		return "", err
	}
	return hex.EncodeToString(value[:]), nil
}

// It revokes every playback URL/request on share/session change.
func stopMediaLocked() error {
	mediaMu.Lock()
	server := mediaServer
	mediaServer = nil
	mediaPaths = map[string]string{}
	sourceMediaPaths = map[string]sourceMediaEntry{}
	sourceMediaOrder = nil
	mediaOrder = nil
	mediaAddress, mediaToken = "", ""
	pending := make([]*activeMediaRequest, 0, len(mediaRequests))
	for request := range mediaRequests {
		pending = append(pending, request)
	}
	mediaMu.Unlock()
	for _, request := range pending {
		request.cancel()
	}
	if server != nil {
		_ = server.Close()
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	for _, request := range pending {
		select {
		case <-request.done:
			if request.closeError != nil {
				return errors.New("Chưa đóng được phiên xem trước; hãy thử lại sau")
			}
		case <-ctx.Done():
			return errors.New("Phiên xem trước chưa dừng; hãy thử lại trước khi ngắt kết nối NAS")
		}
	}
	return nil
}

// StopMedia revokes loopback playback URLs without closing the SMB session.
func StopMedia() {
	_ = stopMediaLocked()
}

// MediaURL exposes one authenticated SMB file to this app's loopback.
// URLs are random capabilities, contain no credentials, and die on stop/disconnect.
func MediaURL(remotePath string) (string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	if err := lockFilesRead(ctx); err != nil {
		return "", errors.New("NAS đang bận xử lý thao tác khác. Hãy thử lại sau.")
	}
	defer filesMu.RUnlock()
	if share == nil {
		return "", errors.New("Chưa kết nối NAS")
	}
	p, err := cleanPath(remotePath, false)
	if err != nil {
		return "", err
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
	id, err := randomToken()
	if err != nil {
		return "", err
	}
	mediaPaths[id] = p
	mediaOrder = append(mediaOrder, id)
	if len(mediaOrder) > 256 {
		delete(mediaPaths, mediaOrder[0])
		mediaOrder = mediaOrder[1:]
	}
	return "http://" + mediaAddress + "/" + mediaToken + "/" + id, nil
}

func serveMedia(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet && r.Method != http.MethodHead {
		w.WriteHeader(405)
		return
	}
	parts := strings.Split(strings.TrimPrefix(r.URL.Path, "/"), "/")
	mediaMu.Lock()
	p, ok := "", false
	sourceID := ""
	if len(parts) == 2 && mediaToken != "" && parts[0] == mediaToken {
		p, ok = mediaPaths[parts[1]]
		if !ok {
			if entry, exists := sourceMediaPaths[parts[1]]; exists {
				p, sourceID, ok = entry.path, entry.sessionID, true
			}
		}
	}
	mediaMu.Unlock()
	if !ok {
		w.WriteHeader(404)
		return
	}
	if r.Header.Get("X-KhoaNAS-Preview") == "1" {
		ctx, cancel := context.WithTimeout(r.Context(), 15*time.Second)
		defer cancel()
		r = r.WithContext(ctx)
	}
	select {
	case mediaSlots <- struct{}{}:
		defer func() { <-mediaSlots }()
	case <-r.Context().Done():
		return
	}
	if err := lockFilesRead(r.Context()); err != nil {
		if r.Context().Err() == nil {
			w.WriteHeader(http.StatusServiceUnavailable)
		}
		return
	}
	// Recheck after waiting: a logout/mount must not expose the same path in a new share.
	mediaMu.Lock()
	stillCurrent := false
	if len(parts) == 2 && mediaToken != "" && parts[0] == mediaToken {
		stillCurrent = mediaPaths[parts[1]] == p
		if !stillCurrent && sourceID != "" {
			entry, exists := sourceMediaPaths[parts[1]]
			stillCurrent = exists && entry.path == p && entry.sessionID == sourceID
		}
	}
	mediaMu.Unlock()
	fileShare := share
	if sourceID != "" {
		if state := sourceShares[sourceID]; state != nil {
			fileShare = state.fs
		} else {
			fileShare = nil
		}
	}
	if !stillCurrent || fileShare == nil || r.Context().Err() != nil {
		filesMu.RUnlock()
		w.WriteHeader(410)
		return
	}
	ctx, cancel := context.WithCancel(r.Context())
	r = r.WithContext(ctx)
	request := &activeMediaRequest{path: p, sourceID: sourceID, cancel: cancel, done: make(chan struct{})}
	mediaMu.Lock()
	mediaRequests[request] = struct{}{}
	mediaMu.Unlock()
	defer func() {
		cancel()
		mediaMu.Lock()
		delete(mediaRequests, request)
		mediaMu.Unlock()
		close(request.done)
	}()
	file, err := fileShare.WithContext(r.Context()).Open(p)
	filesMu.RUnlock()
	if err != nil {
		w.WriteHeader(404)
		return
	}
	defer func() { request.closeError = file.Close() }()
	info, err := file.Stat()
	if err != nil || info.IsDir() {
		w.WriteHeader(404)
		return
	}
	// ServeContent supplies HEAD, length and byte-range seeking. Start with a
	// small SMB read so metadata and first frames do not wait for a large block.
	serveMediaContent(w, r, path.Base(p), info.ModTime(), file, info.Size())
}

func serveMediaContent(w http.ResponseWriter, r *http.Request, name string, modified time.Time, source io.ReaderAt, size int64) {
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	if contentType := mime.TypeByExtension(path.Ext(name)); contentType != "" {
		// Avoid ServeContent reading then rewinding an entire SMB block to sniff
		// a known format, including HEAD requests which need no file payload.
		w.Header().Set("Content-Type", contentType)
	}
	reader := newBufferedSeeker(source, size)
	if r.Header.Get("X-KhoaNAS-Preview") == "1" {
		reader.grow = false
	}
	http.ServeContent(w, r, name, modified, reader)
}

type bufferedSeeker struct {
	section   *io.SectionReader
	buffer    *bufio.Reader
	delivered int
	grow      bool
}

func newBufferedSeeker(source io.ReaderAt, size int64) *bufferedSeeker {
	section := io.NewSectionReader(source, 0, size)
	return &bufferedSeeker{section: section, buffer: bufio.NewReaderSize(section, mediaInitialReadAhead), grow: true}
}
func (b *bufferedSeeker) Read(p []byte) (int, error) {
	if len(p) > b.buffer.Size() {
		p = p[:b.buffer.Size()]
	}
	n, err := b.buffer.Read(p)
	b.delivered += n
	if b.grow && b.delivered >= mediaGrowAfter && b.buffer.Buffered() == 0 && b.buffer.Size() < mediaMaxReadAhead {
		b.buffer = bufio.NewReaderSize(b.section, mediaMaxReadAhead)
	}
	return n, err
}
func (b *bufferedSeeker) Seek(offset int64, whence int) (int64, error) {
	if whence == io.SeekCurrent {
		offset -= int64(b.buffer.Buffered())
	}
	position, err := b.section.Seek(offset, whence)
	if err == nil {
		b.buffer = bufio.NewReaderSize(b.section, mediaInitialReadAhead)
		b.delivered = 0
	}
	return position, err
}

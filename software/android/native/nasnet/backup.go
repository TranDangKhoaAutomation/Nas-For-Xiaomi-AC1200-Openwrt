package nasnet

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net"
	"os"
	"path"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	"github.com/hirochachacha/go-smb2"
)

// Background backup owns a separate authenticated session. It never replaces
// the foreground browser's share, media server or transfer cancellation state.
type backupSession struct {
	ctx      context.Context
	ranges   bool
	scope    string
	conn     net.Conn
	fs       backupFilesystem
	cancel   context.CancelFunc
	stopOnce sync.Once
	unmount  func(context.Context) error
	logoff   func(context.Context) error
	done     atomic.Int64
	total    atomic.Int64
	mu       sync.Mutex
}

var backupMu sync.Mutex
var backups = map[string]*backupSession{}

func BackupStart(host, user, password, shareName string, remote bool) (string, error) {
	if strings.TrimSpace(user) == "" || shareName == "" || strings.ContainsAny(shareName, "/\\\x00") {
		return "", errors.New("Thiếu tài khoản hoặc thư mục chia sẻ sao lưu")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Minute)
	conn, err := dial(ctx, host, "445", remote)
	if err != nil {
		cancel()
		return "", err
	}
	return openBackupSession(ctx, cancel, conn, host, user, password, shareName)
}

func openBackupSession(ctx context.Context, cancel context.CancelFunc, conn net.Conn, host, user, password, shareName string) (string, error) {
	conn.SetDeadline(time.Now().Add(25 * time.Second))
	d := &smb2.Dialer{Negotiator: smb2.Negotiator{RequireMessageSigning: true}, Initiator: &smb2.NTLMInitiator{User: strings.TrimSpace(user), Password: password}}
	ss, err := d.DialContext(ctx, conn)
	password = ""
	if err != nil {
		cancel()
		conn.Close()
		return "", errors.New("Không đăng nhập được SMB để sao lưu")
	}
	fs, err := ss.WithContext(ctx).Mount(shareName)
	if err != nil {
		closeSMBSession(conn, cancel, nil, func(cleanup context.Context) error { return ss.WithContext(cleanup).Logoff() })
		return "", err
	}
	conn.SetDeadline(time.Now().Add(8 * time.Minute))
	b := &backupSession{ctx: ctx, ranges: true, scope: fileScope(host, shareName), conn: conn, fs: smbBackupFilesystem{fs.WithContext(ctx)}, cancel: cancel,
		unmount: func(cleanup context.Context) error { return fs.WithContext(cleanup).Umount() },
		logoff:  func(cleanup context.Context) error { return ss.WithContext(cleanup).Logoff() }}
	// IDs identify in-process sessions only, and contain no credentials.
	id, err := randomToken()
	if err != nil {
		b.stop()
		return "", err
	}
	trackBackupSession(ctx, id, b)
	return id, nil
}

func trackBackupSession(ctx context.Context, id string, b *backupSession) {
	backupMu.Lock()
	backups[id] = b
	backupMu.Unlock()
	go func() {
		<-ctx.Done()
		backupMu.Lock()
		if backups[id] == b {
			delete(backups, id)
		}
		backupMu.Unlock()
		b.stop()
	}()
}

func BackupStop(id string) {
	backupMu.Lock()
	b := backups[id]
	delete(backups, id)
	backupMu.Unlock()
	if b != nil {
		b.stop()
	}
}

func (b *backupSession) stop() {
	b.stopOnce.Do(func() { closeSMBSession(b.conn, b.cancel, b.unmount, b.logoff) })
}

func BackupProgress(id string) string {
	backupMu.Lock()
	b := backups[id]
	backupMu.Unlock()
	if b == nil {
		return "{}"
	}
	return encode(map[string]any{"done": b.done.Load(), "total": b.total.Load()})
}

// BackupPing checks the authenticated share without changing the browser session.
func BackupPing(id string) error {
	backupMu.Lock()
	b := backups[id]
	backupMu.Unlock()
	if b == nil {
		return errors.New("Phiên sao lưu đã dừng")
	}
	b.mu.Lock()
	defer b.mu.Unlock()
	if err := b.conn.SetDeadline(time.Now().Add(15 * time.Second)); err != nil {
		return err
	}
	_, err := b.fs.Stat(".")
	if err != nil {
		return err
	}
	return b.conn.SetDeadline(time.Now().Add(8 * time.Minute))
}

// BackupUploadFD consumes ownership of a duplicated Android read-only FD.
// Hidden partial files survive interruption; a completed file is never replaced.
func BackupUploadFD(id string, fd int64, target string, size int64) (string, error) {
	return backupUploadFD(id, fd, target, "", size, 0)
}

// BackupUploadMediaFD writes new backups without date folders. Existing completed
// or partial backups at the legacy path are reused, including after an upgrade.
func BackupUploadMediaFD(id string, fd int64, target, legacy string, size, modifiedMillis int64) (string, error) {
	return backupUploadFD(id, fd, target, legacy, size, modifiedMillis)
}

// BackupUploadMediaWithMetadataFD also stores portable source metadata beside
// the backup in a hidden, versioned metadata index. The media stream stays raw.
func BackupUploadMediaWithMetadataFD(id string, fd int64, target, legacy string, size, modifiedMillis int64, metadataJSON string) (string, error) {
	return backupUploadFDMetadata(id, fd, target, legacy, size, modifiedMillis, metadataJSON)
}

// BackupEnsureMetadata lazily adds a portable record to an already completed
// backup. It hashes only the NAS copy, never reuploads or rewrites the media.
func BackupEnsureMetadata(id, target, metadataJSON string) (bool, error) {
	backupMu.Lock()
	b := backups[id]
	backupMu.Unlock()
	if b == nil {
		return false, errors.New("Phiên sao lưu đã dừng")
	}
	target, err := cleanPath(target, false)
	if err != nil {
		return false, errors.New("Đích sao lưu không hợp lệ")
	}
	var sourceMeta backupSourceMetadata
	if err = json.Unmarshal([]byte(metadataJSON), &sourceMeta); err != nil || strings.TrimSpace(sourceMeta.OriginalName) == "" {
		return false, errors.New("Metadata sao lưu không hợp lệ")
	}
	b.mu.Lock()
	defer b.mu.Unlock()
	info, err := b.fs.Stat(target)
	if err != nil {
		return false, err
	}
	if info.IsDir() {
		return false, errors.New("Đường dẫn sao lưu là thư mục")
	}
	metadataPath := portableMetadataPath(target)
	if _, err = b.fs.Stat(metadataPath); err == nil {
		return false, nil
	} else if !os.IsNotExist(err) {
		return false, err
	}
	remote, err := b.fs.OpenRead(target)
	if err != nil {
		return false, err
	}
	digest := sha256.New()
	n, hashErr := io.Copy(digest, io.LimitReader(remote, info.Size()))
	closeErr := remote.Close()
	if hashErr != nil {
		return false, hashErr
	}
	if n != info.Size() {
		return false, io.ErrUnexpectedEOF
	}
	if closeErr != nil {
		return false, closeErr
	}
	record := portableBackupMetadata{Version: 1, Path: strings.ReplaceAll(target, "\\", "/"),
		OriginalName: sourceMeta.OriginalName, SourceFolder: sourceMeta.SourceFolder,
		MimeType: sourceMeta.MimeType, Bytes: info.Size(), ModifiedMS: info.ModTime().UnixMilli(),
		TakenMS: sourceMeta.TakenMillis, OriginalLocation: sourceMeta.OriginalLocation, SHA256: hex.EncodeToString(digest.Sum(nil))}
	if err = writePortableBackupMetadata(b.fs, record); err != nil {
		return false, err
	}
	return true, nil
}

func backupUploadFD(id string, fd int64, target, legacy string, size, modifiedMillis int64) (string, error) {
	return backupUploadFDMetadata(id, fd, target, legacy, size, modifiedMillis, "")
}

func backupUploadFDMetadata(id string, fd int64, target, legacy string, size, modifiedMillis int64, metadataJSON string) (string, error) {
	source := os.NewFile(uintptr(fd), "backup-source")
	if source == nil {
		return "", errors.New("Không mở được ảnh/video nguồn")
	}
	defer source.Close()
	backupMu.Lock()
	b := backups[id]
	backupMu.Unlock()
	if b == nil {
		return "", errors.New("Phiên sao lưu đã dừng")
	}
	return uploadBackupMediaMetadata(b, source, target, legacy, size, modifiedMillis, metadataJSON)
}

func uploadBackupSource(b *backupSession, source *os.File, target string, size int64) (string, error) {
	return uploadBackupMedia(b, source, target, "", size, 0)
}

func backupPartialPath(target string) string {
	hash := sha256.Sum256([]byte(target))
	return strings.ReplaceAll(path.Join(path.Dir(strings.ReplaceAll(target, "\\", "/")), ".khoanas-"+hex.EncodeToString(hash[:16])+".part"), "/", "\\")
}

func backupVersionPath(target, digest string, n int) string {
	base := strings.ReplaceAll(target, "\\", "/")
	versionDir := "MyNas-versions/" + digest[:16]
	if n > 1 {
		versionDir += "-" + strconv.Itoa(n)
	}
	return strings.ReplaceAll(path.Join(path.Dir(base), versionDir, path.Base(base)), "/", "\\")
}

func backupFilesEqual(fs backupFilesystem, source *os.File, target string, size int64) (bool, error) {
	remote, err := fs.OpenRead(target)
	if err != nil {
		return false, err
	}
	defer remote.Close()
	if _, err = source.Seek(0, io.SeekStart); err != nil {
		return false, err
	}
	localHash := sha256.New()
	if _, err = io.Copy(localHash, io.LimitReader(source, size)); err != nil {
		return false, err
	}
	if _, err = source.Seek(0, io.SeekStart); err != nil {
		return false, err
	}
	remoteHash := sha256.New()
	if _, err = io.Copy(remoteHash, io.LimitReader(remote, size)); err != nil {
		return false, err
	}
	return bytes.Equal(localHash.Sum(nil), remoteHash.Sum(nil)), nil
}

func chooseBackupTarget(fs backupFilesystem, target, legacy string) (string, error) {
	for i, candidate := range []string{target, backupPartialPath(target), rangePartialPath(target), legacy, backupPartialPath(legacy), rangePartialPath(legacy)} {
		if _, err := fs.Stat(candidate); err == nil {
			if i < 3 {
				return target, nil
			}
			return legacy, nil
		} else if !os.IsNotExist(err) {
			return "", err
		}
	}
	return target, nil
}

func uploadBackupMedia(b *backupSession, source *os.File, target, legacy string, size, modifiedMillis int64) (string, error) {
	return uploadBackupMediaMetadata(b, source, target, legacy, size, modifiedMillis, "")
}

type backupSourceMetadata struct {
	OriginalName     string `json:"originalName"`
	SourceFolder     string `json:"sourceFolder"`
	MimeType         string `json:"mimeType"`
	TakenMillis      int64  `json:"takenMillis"`
	OriginalLocation bool   `json:"originalLocation"`
}

type portableBackupMetadata struct {
	Version          int    `json:"version"`
	Path             string `json:"path"`
	OriginalName     string `json:"originalName"`
	SourceFolder     string `json:"sourceFolder"`
	MimeType         string `json:"mimeType"`
	Bytes            int64  `json:"bytes"`
	ModifiedMS       int64  `json:"modifiedMillis"`
	TakenMS          int64  `json:"takenMillis"`
	OriginalLocation bool   `json:"originalLocation"`
	SHA256           string `json:"sha256"`
}

func uploadBackupMediaMetadata(b *backupSession, source *os.File, target, legacy string, size, modifiedMillis int64, metadataJSON string) (string, error) {
	target, err := cleanPath(target, false)
	if err != nil || size < 0 {
		return "", errors.New("Đích sao lưu không hợp lệ")
	}
	if legacy != "" {
		legacy, err = cleanPath(legacy, false)
		if err != nil {
			return "", errors.New("Đích sao lưu cũ không hợp lệ")
		}
	}
	requestedTarget := target
	paths := []string{target, backupPartialPath(target), rangePartialPath(target), rangeJournalPath(target)}
	if legacy != "" {
		paths = append(paths, legacy, backupPartialPath(legacy), rangePartialPath(legacy), rangeJournalPath(legacy))
	}
	release, err := beginPathActivity(b.scope, true, paths...)
	if err != nil {
		return "", err
	}
	defer release()
	before, err := source.Stat()
	if err != nil {
		return "", err
	}
	if before.Size() != size {
		return "", errors.New("Ảnh nguồn đã thay đổi kích thước")
	}
	var sourceMeta backupSourceMetadata
	var sourceDigest string
	if metadataJSON != "" {
		if err = json.Unmarshal([]byte(metadataJSON), &sourceMeta); err != nil || strings.TrimSpace(sourceMeta.OriginalName) == "" {
			return "", errors.New("Metadata sao lưu không hợp lệ")
		}
		digest := sha256.New()
		if _, err = source.Seek(0, io.SeekStart); err != nil {
			return "", err
		}
		if _, err = io.Copy(digest, io.LimitReader(source, size)); err != nil {
			return "", err
		}
		if _, err = source.Seek(0, io.SeekStart); err != nil {
			return "", err
		}
		sourceDigest = hex.EncodeToString(digest.Sum(nil))
	}
	b.mu.Lock()
	defer b.mu.Unlock()
	if legacy != "" {
		target, err = chooseBackupTarget(b.fs, target, legacy)
		if err != nil {
			return "", err
		}
	}
	setModified := func(p string) error {
		if modifiedMillis <= 0 {
			return nil
		}
		timestamp := time.UnixMilli(modifiedMillis)
		return b.fs.Chtimes(p, timestamp, timestamp)
	}
	finish := func(skipped bool) (string, error) {
		pathValue := strings.ReplaceAll(target, "\\", "/")
		if metadataJSON != "" {
			record := portableBackupMetadata{Version: 1, Path: pathValue, OriginalName: sourceMeta.OriginalName,
				SourceFolder: sourceMeta.SourceFolder, MimeType: sourceMeta.MimeType, Bytes: size,
				ModifiedMS: modifiedMillis, TakenMS: sourceMeta.TakenMillis, OriginalLocation: sourceMeta.OriginalLocation, SHA256: sourceDigest}
			if err := writePortableBackupMetadata(b.fs, record); err != nil {
				return "", err
			}
		}
		return encode(map[string]any{"skipped": skipped, "path": pathValue}), nil
	}
	b.done.Store(0)
	b.total.Store(size)
	versionDigest := sourceDigest
	collision := 0
	triedRequestedTarget := target == requestedTarget
	for {
		if collision > 0 {
			if versionDigest == "" {
				digest := sha256.New()
				if _, err = source.Seek(0, io.SeekStart); err != nil {
					return "", err
				}
				if _, err = io.Copy(digest, io.LimitReader(source, size)); err != nil {
					return "", err
				}
				if _, err = source.Seek(0, io.SeekStart); err != nil {
					return "", err
				}
				versionDigest = hex.EncodeToString(digest.Sum(nil))
			}
			target = backupVersionPath(requestedTarget, versionDigest, collision)
		}
		info, statErr := b.fs.Stat(target)
		if os.IsNotExist(statErr) {
			break
		}
		if statErr != nil {
			return "", statErr
		}
		if !info.IsDir() && info.Size() == size {
			equal, compareErr := backupFilesEqual(b.fs, source, target, size)
			if compareErr != nil {
				return "", compareErr
			}
			if equal {
				if err = setModified(target); err != nil {
					return "", err
				}
				b.done.Store(size)
				return finish(true)
			}
		}
		if !triedRequestedTarget {
			target = requestedTarget
			triedRequestedTarget = true
			continue
		}
		collision++
		if collision > 99 {
			return "", errors.New("Quá nhiều tệp trùng tên trong thư mục sao lưu")
		}
	}
	normalized := strings.ReplaceAll(target, "\\", "/")
	directory := path.Dir(normalized)
	if directory != "." {
		if e := b.fs.MkdirAll(strings.ReplaceAll(directory, "/", "\\"), 0700); e != nil {
			return "", e
		}
	}
	if b.ranges && size >= rangeMinimumSplitSize {
		if err = copyBackupRanges(b, source, target, before, modifiedMillis); err != nil {
			return "", err
		}
		if err = setModified(rangePartialPath(target)); err != nil {
			return "", err
		}
		if err = b.fs.Rename(rangePartialPath(target), target); err != nil {
			return "", err
		}
		if cleanup, ok := b.fs.(interface{ Remove(string) error }); ok {
			_ = cleanup.Remove(rangeJournalPath(target))
		}
		return finish(false)
	}
	partial := backupPartialPath(target)
	destination, err := b.fs.OpenFile(partial, os.O_CREATE|os.O_RDWR, 0600)
	if err != nil {
		return "", err
	}
	closed := false
	defer func() {
		if !closed {
			destination.Close()
		}
	}()
	info, err := destination.Stat()
	if err != nil {
		return "", err
	}
	offset := info.Size()
	if offset > size {
		return "", errors.New("Tệp tạm lớn hơn nguồn; cần kiểm tra thư mục sao lưu")
	}
	if _, err = source.Seek(offset, io.SeekStart); err != nil {
		return "", errors.New("Thư mục nguồn không hỗ trợ đọc tiếp; hãy chọn bộ nhớ thiết bị")
	}
	if _, err = destination.Seek(offset, io.SeekStart); err != nil {
		return "", err
	}
	b.done.Store(offset)
	ctx := b.ctx
	if ctx == nil {
		ctx = context.Background()
	}
	count, err := copySequentialLimited(ctx, backupWriter{destination}, &backupReader{reader: io.LimitReader(source, size-offset), done: &b.done})
	if err != nil {
		return "", err
	}
	if count != size-offset {
		return "", io.ErrUnexpectedEOF
	}
	after, e := source.Stat()
	if e != nil {
		return "", e
	}
	if after.Size() != before.Size() || !after.ModTime().Equal(before.ModTime()) {
		return "", errors.New("Ảnh nguồn đang được sửa; thử lại với phiên bản mới")
	}
	if err = destination.Sync(); err != nil {
		return "", err
	}
	err = destination.Close()
	closed = true
	if err != nil {
		return "", err
	}
	if err = setModified(partial); err != nil {
		return "", err
	}
	// go-smb2 Rename uses ReplaceIfExists=0, including the check/rename race.
	if err = b.fs.Rename(partial, target); err != nil {
		return "", err
	}
	return finish(false)
}

func writePortableBackupMetadata(fs backupFilesystem, record portableBackupMetadata) error {
	encoded, err := json.Marshal(record)
	if err != nil {
		return err
	}
	metadataPath := portableMetadataPath(record.Path)
	metadataDir := strings.ReplaceAll(path.Dir(strings.ReplaceAll(metadataPath, "\\", "/")), "/", "\\")
	metadataPart := backupPartialPath(metadataPath)
	if _, err = fs.Stat(metadataPath); err == nil {
		remote, openErr := fs.OpenRead(metadataPath)
		if openErr != nil {
			return openErr
		}
		defer remote.Close()
		existing, readErr := io.ReadAll(io.LimitReader(remote, int64(len(encoded))+1))
		if readErr != nil {
			return readErr
		}
		var old portableBackupMetadata
		if bytes.Equal(existing, encoded) {
			return nil
		}
		if json.Unmarshal(existing, &old) != nil || old.Version != 1 || old.Path != record.Path || old.SHA256 != record.SHA256 {
			return errors.New("Metadata của bản sao lưu đã tồn tại; không ghi đè")
		}
		// The immutable record already authenticates the exact same media bytes.
		// Keep the first metadata snapshot if optional source fields later differ.
		return nil
	} else if !os.IsNotExist(err) {
		return err
	}
	if err = fs.MkdirAll(metadataDir, 0700); err != nil {
		return err
	}
	file, err := fs.OpenFile(metadataPart, os.O_CREATE|os.O_TRUNC|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	_, writeErr := file.Write(encoded)
	syncErr := file.Sync()
	closeErr := file.Close()
	if writeErr != nil {
		return writeErr
	}
	if syncErr != nil {
		return syncErr
	}
	if closeErr != nil {
		return closeErr
	}
	return fs.Rename(metadataPart, metadataPath)
}

func portableMetadataPath(target string) string {
	normalized := strings.ReplaceAll(target, "\\", "/")
	key := sha256.Sum256([]byte(normalized))
	return strings.ReplaceAll(path.Join(path.Dir(normalized), ".mynas-metadata", hex.EncodeToString(key[:])+".json"), "/", "\\")
}

type backupReader struct {
	reader io.Reader
	done   *atomic.Int64
}

type backupWriter struct{ io.Writer }

func (r *backupReader) Read(p []byte) (int, error) {
	n, e := r.reader.Read(p)
	r.done.Add(int64(n))
	return n, e
}

// Small filesystem boundary lets offline tests exercise interruption/resume
// against real files without replacing SMB authentication or transport tests.
type backupFile interface {
	io.Writer
	io.Seeker
	Stat() (os.FileInfo, error)
	Sync() error
	Close() error
}
type backupFilesystem interface {
	Stat(string) (os.FileInfo, error)
	OpenRead(string) (io.ReadCloser, error)
	MkdirAll(string, os.FileMode) error
	OpenFile(string, int, os.FileMode) (backupFile, error)
	Rename(string, string) error
	Chtimes(string, time.Time, time.Time) error
}
type smbBackupFilesystem struct{ *smb2.Share }

func normalizeBackupStatError(p string, err error) error {
	var response *smb2.ResponseError
	// go-smb2 maps OBJECT_NAME/PATH_NOT_FOUND but not STATUS_NO_SUCH_FILE.
	// Servers may return the latter while probing a new backup destination.
	if errors.As(err, &response) && response.Code == 0xC000000F {
		return &os.PathError{Op: "stat", Path: p, Err: os.ErrNotExist}
	}
	return err
}

func (s smbBackupFilesystem) Stat(p string) (os.FileInfo, error) {
	info, err := s.Share.Stat(p)
	return info, normalizeBackupStatError(p, err)
}

func (s smbBackupFilesystem) OpenRead(p string) (io.ReadCloser, error) { return s.Share.Open(p) }

func (s smbBackupFilesystem) OpenFile(p string, f int, m os.FileMode) (backupFile, error) {
	return s.Share.OpenFile(p, f, m)
}

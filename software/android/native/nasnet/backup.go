package nasnet

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"
	"net"
	"os"
	"path"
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

func backupUploadFD(id string, fd int64, target, legacy string, size, modifiedMillis int64) (string, error) {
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
	return uploadBackupMedia(b, source, target, legacy, size, modifiedMillis)
}

func uploadBackupSource(b *backupSession, source *os.File, target string, size int64) (string, error) {
	return uploadBackupMedia(b, source, target, "", size, 0)
}

func backupPartialPath(target string) string {
	hash := sha256.Sum256([]byte(target))
	return strings.ReplaceAll(path.Join(path.Dir(strings.ReplaceAll(target, "\\", "/")), ".khoanas-"+hex.EncodeToString(hash[:16])+".part"), "/", "\\")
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
	b.done.Store(0)
	b.total.Store(size)
	if info, e := b.fs.Stat(target); e == nil {
		if !info.IsDir() && info.Size() == size {
			if err = setModified(target); err != nil {
				return "", err
			}
			b.done.Store(size)
			return encode(map[string]any{"skipped": true, "path": strings.ReplaceAll(target, "\\", "/")}), nil
		}
		return "", errors.New("Tệp đích đã tồn tại với kích thước khác; không ghi đè")
	} else if !os.IsNotExist(e) {
		return "", e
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
		return encode(map[string]any{"skipped": false, "path": strings.ReplaceAll(target, "\\", "/")}), nil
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
	return encode(map[string]any{"skipped": false, "path": strings.ReplaceAll(target, "\\", "/")}), nil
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

func (s smbBackupFilesystem) OpenFile(p string, f int, m os.FileMode) (backupFile, error) {
	return s.Share.OpenFile(p, f, m)
}

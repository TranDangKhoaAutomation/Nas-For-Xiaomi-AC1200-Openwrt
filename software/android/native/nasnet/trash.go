package nasnet

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path"
	"regexp"
	"sort"
	"strings"
	"time"

	"github.com/hirochachacha/go-smb2"
)

const trashRoot = ".mynas-trash"
const trashMarker = "My Nas trash v1\n"

var trashID = regexp.MustCompile(`^[0-9]{13}-[a-f0-9]{16}$`)

type trashRecord struct {
	Version   int    `json:"version"`
	ID        string `json:"id"`
	Path      string `json:"path"`
	Name      string `json:"name"`
	Directory bool   `json:"directory"`
	Size      int64  `json:"size"`
	Deleted   int64  `json:"deleted"`
	Purging   bool   `json:"purging,omitempty"`
}
type trashFilesystem interface {
	Stat(string) (os.FileInfo, error)
	ReadDir(string) ([]os.FileInfo, error)
	Mkdir(string, os.FileMode) error
	MkdirAll(string, os.FileMode) error
	WriteFile(string, []byte, os.FileMode) error
	ReadSmall(string) ([]byte, error)
	Rename(string, string) error
	Remove(string) error
	RemoveAll(string) error
}
type smbTrashFilesystem struct{ *smb2.Share }

func (f smbTrashFilesystem) ReadSmall(name string) ([]byte, error) {
	file, err := f.Open(name)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	info, err := file.Stat()
	if err != nil {
		return nil, err
	}
	return readSizedTrash(file, info.Size())
}
func readSizedTrash(r io.ReaderAt, size int64) ([]byte, error) {
	if size < 0 || size > 16384 {
		return nil, errors.New("Thông tin thùng rác quá lớn")
	}
	// Bound SMB reads to the advertised length. Some servers reject the extra
	// read beyond EOF performed by io.ReadAll on a plain network file.
	return io.ReadAll(io.NewSectionReader(r, 0, size))
}
func readTrashSmall(r io.Reader) ([]byte, error) {
	b, err := io.ReadAll(io.LimitReader(r, 16385))
	if err == nil && len(b) > 16384 {
		err = errors.New("Thông tin thùng rác quá lớn")
	}
	return b, err
}

type trashStore struct{ fs trashFilesystem }

func trashMissing(err error) bool {
	if os.IsNotExist(err) {
		return true
	}
	var response *smb2.ResponseError
	if errors.As(err, &response) {
		switch response.Code {
		case 0xC000000F, 0xC0000034, 0xC000003A:
			return true
		}
	}
	return false
}
func trashExists(err error) bool {
	if os.IsExist(err) {
		return true
	}
	var response *smb2.ResponseError
	return errors.As(err, &response) && response.Code == 0xC0000035
}

func trashPath(p string) (string, error) {
	p, err := cleanPath(p, false)
	p = strings.ReplaceAll(p, "\\", "/")
	if err != nil {
		return "", err
	}
	if strings.EqualFold(strings.Split(p, "/")[0], trashRoot) {
		return "", errors.New("Dùng trang Thùng rác để khôi phục hoặc xóa vĩnh viễn")
	}
	return p, nil
}
func (s trashStore) owned() bool {
	return s.verifyOwned() == nil
}
func (s trashStore) verifyOwned() error {
	b, err := s.fs.ReadSmall(path.Join(trashRoot, ".format"))
	if err != nil {
		return fmt.Errorf("Không đọc được dấu định dạng thùng rác: %w", err)
	}
	if string(b) != trashMarker {
		return errors.New("Thư mục thùng rác chưa có định dạng My Nas; dữ liệu được giữ nguyên")
	}
	return nil
}
func (s trashStore) ensure() error {
	if s.owned() {
		return nil
	}
	entries, err := s.fs.ReadDir(trashRoot)
	if trashMissing(err) {
		if err = s.fs.Mkdir(trashRoot, 0700); err != nil && !trashExists(err) {
			return err
		}
		entries, err = s.fs.ReadDir(trashRoot)
	}
	if err != nil {
		return err
	}
	if len(entries) > 0 {
		return errors.New("Thư mục .mynas-trash đã có dữ liệu khác; chưa thể dùng làm thùng rác")
	}
	return s.fs.WriteFile(path.Join(trashRoot, ".format"), []byte(trashMarker), 0600)
}
func (s trashStore) record(id string) (trashRecord, error) {
	var r trashRecord
	if !trashID.MatchString(id) || !s.owned() {
		return r, errors.New("Mục thùng rác không hợp lệ")
	}
	b, err := s.fs.ReadSmall(path.Join(trashRoot, id, "metadata.json"))
	if err != nil {
		return r, err
	}
	if err = json.Unmarshal(b, &r); err != nil {
		return r, errors.New("Chưa đọc được thông tin khôi phục của mục này")
	}
	p, err := trashPath(r.Path)
	if err != nil || r.Version != 1 || r.ID != id || p != r.Path || r.Name != path.Base(p) || r.Deleted <= 0 {
		return r, errors.New("Thông tin khôi phục không hợp lệ; dữ liệu vẫn được giữ trong thùng rác")
	}
	return r, nil
}
func (s trashStore) move(p string) (trashRecord, error) {
	var r trashRecord
	p, err := trashPath(p)
	if err != nil {
		return r, err
	}
	info, err := s.fs.Stat(p)
	if err != nil {
		return r, err
	}
	if err = s.ensure(); err != nil {
		return r, err
	}
	token, err := randomToken()
	if err != nil {
		return r, err
	}
	now := time.Now().UnixMilli()
	id := fmt.Sprintf("%013d-%s", now, token[:16])
	slot := path.Join(trashRoot, id)
	if err = s.fs.Mkdir(slot, 0700); err != nil {
		return r, err
	}
	r = trashRecord{Version: 1, ID: id, Path: p, Name: path.Base(p), Directory: info.IsDir(), Size: info.Size(), Deleted: now}
	b, _ := json.Marshal(r)
	if err = s.fs.WriteFile(path.Join(slot, "metadata.json"), b, 0600); err != nil {
		return r, err
	}
	// Write recovery metadata before the atomic move. On any ambiguous network
	// failure preserve the slot; never recursively clean up a possibly moved file.
	if err = s.fs.Rename(p, path.Join(slot, "data")); err != nil {
		return r, err
	}
	return r, nil
}
func (s trashStore) restore(id string) (trashRecord, error) {
	r, err := s.record(id)
	if err != nil {
		return r, err
	}
	if r.Purging {
		return r, errors.New("Mục này đã bắt đầu xóa vĩnh viễn; có thể chỉ còn một phần dữ liệu. Tiếp tục xóa hoặc kiểm tra dữ liệu còn lại trên NAS")
	}
	if _, err = s.fs.Stat(r.Path); err == nil {
		return r, errors.New("Đã có mục cùng tên ở vị trí cũ. Đổi tên mục đó rồi khôi phục lại")
	} else if !trashMissing(err) {
		return r, err
	}
	if parent := path.Dir(r.Path); parent != "." {
		if err = s.fs.MkdirAll(parent, 0700); err != nil {
			return r, err
		}
	}
	// SMB Rename uses ReplaceIfExists=0: even a concurrent new file is preserved.
	if err = s.fs.Rename(path.Join(trashRoot, id, "data"), r.Path); err != nil {
		return r, err
	}
	_ = s.fs.Remove(path.Join(trashRoot, id, "metadata.json"))
	_ = s.fs.Remove(path.Join(trashRoot, id))
	return r, nil
}
func (s trashStore) purge(id string) error {
	r, err := s.record(id)
	if err != nil {
		return err
	}
	slot := path.Join(trashRoot, id)
	r.Purging = true
	b, _ := json.Marshal(r)
	if err = s.fs.WriteFile(path.Join(slot, "metadata.json"), b, 0600); err != nil {
		return err
	}
	// Keep metadata if recursive deletion stops halfway; otherwise a remaining
	// payload would silently lose its identity and look fully restorable.
	if err = s.fs.RemoveAll(path.Join(slot, "data")); err != nil && !trashMissing(err) {
		return err
	}
	_ = s.fs.Remove(path.Join(slot, "metadata.json"))
	_ = s.fs.Remove(slot)
	return nil
}
func (s trashStore) list(offset int64) (string, error) {
	if offset < 0 {
		return "", errors.New("Vị trí thùng rác không hợp lệ")
	}
	entries, err := s.fs.ReadDir(trashRoot)
	if trashMissing(err) {
		return encode(map[string]any{"items": []trashRecord{}, "next": -1}), nil
	}
	if err != nil {
		return "", err
	}
	if err = s.verifyOwned(); err != nil {
		return "", err
	}
	ids := []string{}
	for _, e := range entries {
		if e.IsDir() && trashID.MatchString(e.Name()) {
			ids = append(ids, e.Name())
		}
	}
	sort.Sort(sort.Reverse(sort.StringSlice(ids)))
	items := []trashRecord{}
	offset = min(offset, int64(len(ids)))
	end := min(int64(len(ids)), offset+25)
	invalid := 0
	for i := offset; i < end; i++ {
		r, e := s.record(ids[i])
		if e != nil {
			invalid++
			continue
		}
		info, e := s.fs.Stat(path.Join(trashRoot, r.ID, "data"))
		if trashMissing(e) && r.Purging {
			items = append(items, r)
			continue
		}
		if e != nil || info.IsDir() != r.Directory {
			invalid++
			continue
		}
		items = append(items, r)
	}
	next := int64(-1)
	if end < int64(len(ids)) {
		next = end
	}
	return encode(map[string]any{"items": items, "next": next, "invalid": invalid}), nil
}
func Trash(p string) (string, error) {
	filesMu.Lock()
	defer filesMu.Unlock()
	if share == nil {
		return "", errors.New("Chưa kết nối NAS")
	}
	p, err := trashPath(p)
	if err != nil {
		return "", err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	release, err := beginPathActivity(fileScope(activeHost, activeShare), false, p, trashRoot)
	if err != nil {
		return "", err
	}
	defer release()
	if err = revokeMediaPathLocked(ctx, p); err != nil {
		return "", err
	}
	r, err := (trashStore{smbTrashFilesystem{share.WithContext(ctx)}}).move(p)
	if err != nil {
		return "", err
	}
	return encode(r), nil
}
func TrashList(offset int64) (string, error) {
	filesMu.Lock()
	defer filesMu.Unlock()
	if share == nil {
		return "", errors.New("Chưa kết nối NAS")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	return (trashStore{smbTrashFilesystem{share.WithContext(ctx)}}).list(offset)
}
func TrashRestore(id string) (string, error) {
	filesMu.Lock()
	defer filesMu.Unlock()
	if share == nil {
		return "", errors.New("Chưa kết nối NAS")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	s := trashStore{smbTrashFilesystem{share.WithContext(ctx)}}
	r, err := s.record(id)
	if err != nil {
		return "", err
	}
	release, err := beginPathActivity(fileScope(activeHost, activeShare), false, r.Path, trashRoot)
	if err != nil {
		return "", err
	}
	defer release()
	r, err = s.restore(id)
	if err != nil {
		return "", err
	}
	return encode(r), nil
}

// Called only after the user confirms permanent deletion in the Trash screen.
func TrashPurge(id string) error {
	filesMu.Lock()
	defer filesMu.Unlock()
	if share == nil {
		return errors.New("Chưa kết nối NAS")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()
	s := trashStore{smbTrashFilesystem{share.WithContext(ctx)}}
	if _, err := s.record(id); err != nil {
		return err
	}
	p := path.Join(trashRoot, id)
	release, err := beginPathActivity(fileScope(activeHost, activeShare), false, p)
	if err != nil {
		return err
	}
	defer release()
	if err = revokeMediaPathLocked(ctx, p); err != nil {
		return err
	}
	return s.purge(id)
}

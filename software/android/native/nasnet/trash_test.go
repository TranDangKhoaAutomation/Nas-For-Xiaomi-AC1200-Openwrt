package nasnet

import (
	"bytes"
	"encoding/json"
	"errors"
	"github.com/hirochachacha/go-smb2"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestTrashMissingDoesNotConfusePermissionsWithAbsentFiles(t *testing.T) {
	for _, code := range []uint32{0xC000000F, 0xC0000034, 0xC000003A} {
		if !trashMissing(&os.PathError{Op: "open", Path: "fixture", Err: &smb2.ResponseError{Code: code}}) {
			t.Fatal("missing SMB status not recognized", code)
		}
	}
	if trashMissing(&smb2.ResponseError{Code: 0xC0000022}) {
		t.Fatal("permission denial treated as an empty trash")
	}
}

type localTrashFilesystem struct {
	root          string
	renameFailure error
	beforeRename  func(string, string)
	removeFailure error
	beforeRemove  func(string)
}

func (f *localTrashFilesystem) p(p string) string {
	return filepath.Join(f.root, filepath.FromSlash(p))
}
func (f *localTrashFilesystem) Stat(p string) (os.FileInfo, error) { return os.Stat(f.p(p)) }
func (f *localTrashFilesystem) ReadDir(p string) ([]os.FileInfo, error) {
	entries, e := os.ReadDir(f.p(p))
	if e != nil {
		return nil, e
	}
	out := []os.FileInfo{}
	for _, entry := range entries {
		info, e := entry.Info()
		if e != nil {
			return nil, e
		}
		out = append(out, info)
	}
	return out, nil
}
func (f *localTrashFilesystem) Mkdir(p string, m os.FileMode) error    { return os.Mkdir(f.p(p), m) }
func (f *localTrashFilesystem) MkdirAll(p string, m os.FileMode) error { return os.MkdirAll(f.p(p), m) }
func (f *localTrashFilesystem) WriteFile(p string, b []byte, m os.FileMode) error {
	return os.WriteFile(f.p(p), b, m)
}
func (f *localTrashFilesystem) ReadSmall(p string) ([]byte, error) {
	r, e := os.Open(f.p(p))
	if e != nil {
		return nil, e
	}
	defer r.Close()
	info, e := r.Stat()
	if e != nil {
		return nil, e
	}
	return readSizedTrash(r, info.Size())
}

type strictTrashReader struct{ data []byte }

func (r strictTrashReader) ReadAt(p []byte, off int64) (int, error) {
	if off < 0 || off+int64(len(p)) > int64(len(r.data)) {
		return 0, errors.New("server rejected read past EOF")
	}
	return copy(p, r.data[off:]), nil
}
func TestTrashSmallReadNeverRequestsPastKnownEnd(t *testing.T) {
	r := strictTrashReader{[]byte(trashMarker)}
	b, err := readSizedTrash(r, int64(len(r.data)))
	if err != nil || string(b) != trashMarker {
		t.Fatalf("marker read: %q %v", b, err)
	}
	if _, err = readSizedTrash(r, 16385); err == nil {
		t.Fatal("oversized metadata accepted")
	}
}
func (f *localTrashFilesystem) Rename(a, b string) error {
	if f.beforeRename != nil {
		f.beforeRename(a, b)
	}
	if f.renameFailure != nil {
		return f.renameFailure
	}
	// Match SMB Rename's ReplaceIfExists=0, including on Unix test hosts.
	if _, e := f.Stat(b); e == nil {
		return os.ErrExist
	}
	return os.Rename(f.p(a), f.p(b))
}
func (f *localTrashFilesystem) Remove(p string) error { return os.Remove(f.p(p)) }
func (f *localTrashFilesystem) RemoveAll(p string) error {
	if f.beforeRemove != nil {
		f.beforeRemove(p)
	}
	if f.removeFailure != nil {
		return f.removeFailure
	}
	return os.RemoveAll(f.p(p))
}

func TestTrashInterruptedPurgeRetainsIdentityAndNeverPromisesFullRestore(t *testing.T) {
	s, f := trashFixture(t)
	f.MkdirAll("album", 0700)
	f.WriteFile("album/a.jpg", []byte("a"), 0600)
	f.WriteFile("album/b.jpg", []byte("b"), 0600)
	r, e := s.move("album")
	if e != nil {
		t.Fatal(e)
	}
	f.beforeRemove = func(p string) { f.Remove(p + "/a.jpg") }
	f.removeFailure = os.ErrPermission
	if e = s.purge(r.ID); e == nil {
		t.Fatal("partial purge was reported complete")
	}
	r, e = s.record(r.ID)
	if e != nil || !r.Purging {
		t.Fatal("recovery metadata lost after partial purge", e)
	}
	if _, e = s.restore(r.ID); e == nil {
		t.Fatal("partial data offered as complete restore")
	}
	if _, e = f.Stat(trashRoot + "/" + r.ID + "/data/b.jpg"); e != nil {
		t.Fatal("remaining content removed", e)
	}
	f.beforeRemove = nil
	f.removeFailure = nil
	if e = s.purge(r.ID); e != nil {
		t.Fatal(e)
	}
	if _, e = f.Stat(trashRoot + "/" + r.ID); !os.IsNotExist(e) {
		t.Fatal("completed purge slot retained")
	}
}
func trashFixture(t *testing.T) (trashStore, *localTrashFilesystem) {
	t.Helper()
	f := &localTrashFilesystem{root: t.TempDir()}
	return trashStore{f}, f
}
func TestTrashFolderRestoresAfterParentRemoval(t *testing.T) {
	s, f := trashFixture(t)
	f.MkdirAll("album/day", 0700)
	f.WriteFile("album/day/image.jpg", []byte("original"), 0600)
	r, e := s.move("album/day")
	if e != nil {
		t.Fatal(e)
	}
	if _, e = f.Stat("album/day"); !os.IsNotExist(e) {
		t.Fatal("original still present")
	}
	f.Remove("album")
	if _, e = s.restore(r.ID); e != nil {
		t.Fatal(e)
	}
	b, e := os.ReadFile(f.p("album/day/image.jpg"))
	if e != nil || string(b) != "original" {
		t.Fatal("restored content differs", e)
	}
	if _, e = f.Stat(trashRoot + "/" + r.ID); !os.IsNotExist(e) {
		t.Fatal("restored slot retained")
	}
}
func TestTrashRestoreNeverReplacesConflictingFile(t *testing.T) {
	s, f := trashFixture(t)
	f.WriteFile("photo.jpg", []byte("original"), 0600)
	r, e := s.move("photo.jpg")
	if e != nil {
		t.Fatal(e)
	}
	f.WriteFile("photo.jpg", []byte("new-file"), 0600)
	if _, e = s.restore(r.ID); e == nil {
		t.Fatal("conflicting file replaced")
	}
	b, _ := os.ReadFile(f.p("photo.jpg"))
	if string(b) != "new-file" {
		t.Fatal("new file changed")
	}
	f.Remove("photo.jpg")
	f.beforeRename = func(a, b string) { f.WriteFile(b, []byte("concurrent"), 0600) }
	if _, e = s.restore(r.ID); e == nil {
		t.Fatal("concurrent file replaced")
	}
	b, _ = os.ReadFile(f.p(trashRoot + "/" + r.ID + "/data"))
	if string(b) != "original" {
		t.Fatal("trash content lost")
	}
}
func TestTrashAmbiguousMoveRetainsRecoveryData(t *testing.T) {
	s, f := trashFixture(t)
	f.WriteFile("image.jpg", []byte("original"), 0600)
	f.beforeRename = func(a, b string) {
		if e := os.Rename(f.p(a), f.p(b)); e != nil {
			t.Fatal(e)
		}
	}
	f.renameFailure = errors.New("connection lost after server committed rename")
	if _, e := s.move("image.jpg"); e == nil {
		t.Fatal("simulated error lost")
	}
	data, e := s.list(0)
	if e != nil {
		t.Fatal(e)
	}
	var listing struct{ Items []trashRecord }
	json.Unmarshal([]byte(data), &listing)
	if len(listing.Items) != 1 {
		t.Fatal("moved file no longer recoverable", data)
	}
	b, _ := os.ReadFile(f.p(trashRoot + "/" + listing.Items[0].ID + "/data"))
	if string(b) != "original" {
		t.Fatal("moved file deleted")
	}
}
func TestTrashRejectsForeignFolderAndCorruptMetadata(t *testing.T) {
	s, f := trashFixture(t)
	f.Mkdir(trashRoot, 0700)
	f.WriteFile(trashRoot+"/user.txt", []byte("keep"), 0600)
	f.WriteFile("image.jpg", []byte("original"), 0600)
	if _, e := s.move("image.jpg"); e == nil {
		t.Fatal("foreign folder adopted")
	}
	f.RemoveAll(trashRoot)
	r, e := s.move("image.jpg")
	if e != nil {
		t.Fatal(e)
	}
	r.Path = "../outside"
	b, _ := json.Marshal(r)
	f.WriteFile(trashRoot+"/"+r.ID+"/metadata.json", b, 0600)
	if _, e = s.restore(r.ID); e == nil {
		t.Fatal("path traversal accepted")
	}
	if e = s.purge(r.ID); e == nil {
		t.Fatal("corrupt metadata authorized deletion")
	}
	if _, e = f.Stat(trashRoot + "/" + r.ID + "/data"); e != nil {
		t.Fatal("corrupt record data removed")
	}
	for _, p := range []string{"", "../outside", trashRoot, ".MYNAS-TRASH/file"} {
		if _, e = trashPath(p); e == nil {
			t.Fatal("unsafe path accepted", p)
		}
	}
	if _, e = readTrashSmall(bytes.NewBufferString(strings.Repeat("x", 16385))); e == nil {
		t.Fatal("oversized metadata accepted")
	}
}
func TestTrashPaginationAndExplicitPurge(t *testing.T) {
	s, f := trashFixture(t)
	for i := range 27 {
		p := string(rune('a'+i)) + ".jpg"
		f.WriteFile(p, []byte("photo"), 0600)
		if _, e := s.move(p); e != nil {
			t.Fatal(e)
		}
	}
	var page struct {
		Items []trashRecord
		Next  int64
	}
	data, e := s.list(0)
	if e != nil {
		t.Fatal(e)
	}
	json.Unmarshal([]byte(data), &page)
	if len(page.Items) != 25 || page.Next != 25 {
		t.Fatal("page boundary", data)
	}
	id := page.Items[0].ID
	data, e = s.list(page.Next)
	if e != nil {
		t.Fatal(e)
	}
	json.Unmarshal([]byte(data), &page)
	if len(page.Items) != 2 || page.Next != -1 {
		t.Fatal("last page", data)
	}
	if e = s.purge(id); e != nil {
		t.Fatal(e)
	}
	if _, e = f.Stat(trashRoot + "/" + id); !os.IsNotExist(e) {
		t.Fatal("purged slot retained")
	}
}

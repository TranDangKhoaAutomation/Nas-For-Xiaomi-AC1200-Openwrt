package nasnet

import (
	"bytes"
	"encoding/json"
	"errors"
	"github.com/hirochachacha/go-smb2"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestBackupStatMissingStatusDoesNotMaskOtherErrors(t *testing.T) {
	missing := &os.PathError{Op: "stat", Path: "photo.jpg", Err: &smb2.ResponseError{Code: 0xC000000F}}
	if !os.IsNotExist(normalizeBackupStatError("photo.jpg", missing)) {
		t.Fatal("missing SMB file was not normalized")
	}
	for _, code := range []uint32{0xC0000022, 0xC00000B5} {
		err := &smb2.ResponseError{Code: code}
		if normalized := normalizeBackupStatError("photo.jpg", err); normalized != err || os.IsNotExist(normalized) {
			t.Fatal("permission/transport error treated as missing")
		}
	}
}

func backupFixture(t *testing.T) (*os.File, []byte) {
	t.Helper()
	data := bytes.Repeat([]byte("media-original"), 100000)
	p := filepath.Join(t.TempDir(), "source.jpg")
	if err := os.WriteFile(p, data, 0600); err != nil {
		t.Fatal(err)
	}
	f, err := os.Open(p)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { f.Close() })
	return f, data
}

func TestMediaBackupFlatLayoutPreservesTimestampAndBytes(t *testing.T) {
	input, data := backupFixture(t)
	fs := &diskBackupFS{root: t.TempDir()}
	b := &backupSession{fs: fs}
	stamp := time.Date(2021, 4, 12, 3, 4, 5, 0, time.UTC)
	target := "Photos/image_revision.jpg"
	reply, err := uploadBackupMedia(b, input, target, "Photos/source/2021/04/image_revision.jpg", int64(len(data)), stamp.UnixMilli())
	if err != nil {
		t.Fatal(err)
	}
	var result map[string]any
	if err = json.Unmarshal([]byte(reply), &result); err != nil || result["path"] != target {
		t.Fatal(reply, err)
	}
	actual, err := os.ReadFile(fs.p(target))
	if err != nil || !bytes.Equal(actual, data) {
		t.Fatal("media bytes changed", err)
	}
	info, err := os.Stat(fs.p(target))
	if err != nil || !info.ModTime().Equal(stamp) {
		t.Fatal("original modified date lost", err)
	}
	children, err := os.ReadDir(fs.p("Photos"))
	if err != nil || len(children) != 1 || children[0].IsDir() {
		t.Fatal("created source/date folders", err)
	}
	if _, err = input.Seek(0, 0); err != nil {
		t.Fatal(err)
	}
	original, err := os.ReadFile(input.Name())
	if err != nil || !bytes.Equal(original, data) {
		t.Fatal("source was changed", err)
	}
}

func TestMediaBackupReusesLegacyCompleteAndPartial(t *testing.T) {
	for _, completed := range []bool{false, true} {
		t.Run(map[bool]string{false: "partial", true: "completed"}[completed], func(t *testing.T) {
			input, data := backupFixture(t)
			fs := &diskBackupFS{root: t.TempDir(), fail: !completed}
			b := &backupSession{fs: fs}
			legacy := "Photos/source/2021/04/image_revision.jpg"
			_, err := uploadBackupSource(b, input, legacy, int64(len(data)))
			if completed && err != nil || !completed && err == nil {
				t.Fatal("unexpected setup result", err)
			}
			reply, err := uploadBackupMedia(b, input, "Photos/image_revision.jpg", legacy, int64(len(data)), 1600000000000)
			if err != nil {
				t.Fatal(err)
			}
			var result map[string]any
			json.Unmarshal([]byte(reply), &result)
			if result["path"] != legacy || result["skipped"] != completed {
				t.Fatal("did not reuse legacy backup", reply)
			}
			actual, err := os.ReadFile(fs.p(legacy))
			if err != nil || !bytes.Equal(actual, data) {
				t.Fatal("legacy resume corrupted bytes", err)
			}
			if _, err = os.Stat(fs.p("Photos/image_revision.jpg")); !os.IsNotExist(err) {
				t.Fatal("created a duplicate in new layout")
			}
		})
	}
}

type timestampFailureFS struct {
	*diskBackupFS
	failTime bool
}

func (f *timestampFailureFS) Chtimes(p string, a, m time.Time) error {
	if f.failTime {
		f.failTime = false
		return errors.New("simulated metadata failure")
	}
	return f.diskBackupFS.Chtimes(p, a, m)
}

func TestMediaBackupDoesNotCommitUntilMetadataIsStored(t *testing.T) {
	input, data := backupFixture(t)
	fs := &timestampFailureFS{diskBackupFS: &diskBackupFS{root: t.TempDir()}, failTime: true}
	b := &backupSession{fs: fs}
	target := "Photos/image.jpg"
	if _, err := uploadBackupMedia(b, input, target, "", int64(len(data)), 1600000000000); err == nil {
		t.Fatal("expected metadata failure")
	}
	if _, err := fs.Stat(target); !os.IsNotExist(err) {
		t.Fatal("exposed unfinished backup")
	}
	if _, err := uploadBackupMedia(b, input, target, "", int64(len(data)), 1600000000000); err != nil {
		t.Fatal("could not retry complete partial", err)
	}
	actual, _ := os.ReadFile(fs.p(target))
	if !bytes.Equal(actual, data) {
		t.Fatal("retry duplicated bytes")
	}
	if _, err := uploadBackupMedia(b, input, "Photos/next.jpg", "../outside.jpg", int64(len(data)), 0); err == nil {
		t.Fatal("accepted unsafe legacy path")
	}
}

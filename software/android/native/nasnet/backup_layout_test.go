package nasnet

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"github.com/hirochachacha/go-smb2"
	"os"
	"path/filepath"
	"strings"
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

func TestRecheckLegacyPathSkipsSameBytesOrUsesOriginalNameForChangedBytes(t *testing.T) {
	for _, same := range []bool{true, false} {
		t.Run(map[bool]string{true: "same-content-skips-legacy", false: "different-content-uses-new-name"}[same], func(t *testing.T) {
			input, data := backupFixture(t)
			fs := &diskBackupFS{root: t.TempDir()}
			legacy := "Photos/source/2021/04/IMG_1_abc123.jpg"
			if err := os.MkdirAll(filepath.Dir(fs.p(legacy)), 0700); err != nil {
				t.Fatal(err)
			}
			old := append([]byte(nil), data...)
			if !same {
				old[0] ^= 0xff
			}
			if err := os.WriteFile(fs.p(legacy), old, 0600); err != nil {
				t.Fatal(err)
			}
			target := "Photos/DCIM/Camera/IMG_1.jpg"
			reply, err := uploadBackupMedia(&backupSession{fs: fs}, input, target, legacy, int64(len(data)), 1700000000000)
			if err != nil {
				t.Fatal(err)
			}
			var result map[string]any
			if err = json.Unmarshal([]byte(reply), &result); err != nil {
				t.Fatal(err)
			}
			if same {
				if result["path"] != legacy || result["skipped"] != true {
					t.Fatalf("identical legacy file not reused: %s", reply)
				}
			} else {
				if result["path"] != target || result["skipped"] != false {
					t.Fatalf("changed file did not use original-name target: %s", reply)
				}
				newData, readErr := os.ReadFile(fs.p(target))
				if readErr != nil || !bytes.Equal(newData, data) {
					t.Fatal("new target bytes differ", readErr)
				}
			}
			oldData, readErr := os.ReadFile(fs.p(legacy))
			if readErr != nil || !bytes.Equal(oldData, old) {
				t.Fatal("legacy file was modified", readErr)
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

func TestBackupMediaWritesPortableMetadataWithoutChangingBytes(t *testing.T) {
	input, data := backupFixture(t)
	fs := &diskBackupFS{root: t.TempDir()}
	b := &backupSession{fs: fs}
	metadata := `{"originalName":"IMG_1001.jpg","sourceFolder":"DCIM/Camera","mimeType":"image/jpeg","takenMillis":1699999999000}`
	result, err := uploadBackupMediaMetadata(b, input, "Photos/DCIM/Camera/IMG_1001.jpg", "", int64(len(data)), 1700000000000, metadata)
	if err != nil {
		t.Fatal(err)
	}
	var uploaded map[string]any
	if err := json.Unmarshal([]byte(result), &uploaded); err != nil || uploaded["path"] != "Photos/DCIM/Camera/IMG_1001.jpg" {
		t.Fatalf("unexpected uploaded path: %v %v", uploaded, err)
	}
	actual, err := os.ReadFile(fs.p("Photos/DCIM/Camera/IMG_1001.jpg"))
	if err != nil || !bytes.Equal(actual, data) {
		t.Fatal("backup changed image bytes", err)
	}
	files, err := filepath.Glob(filepath.Join(fs.root, "Photos", "DCIM", "Camera", ".mynas-metadata", "*.json"))
	if err != nil || len(files) != 1 {
		t.Fatalf("portable metadata record missing: %d %v", len(files), err)
	}
	encoded, err := os.ReadFile(files[0])
	if err != nil {
		t.Fatal(err)
	}
	var record portableBackupMetadata
	if err := json.Unmarshal(encoded, &record); err != nil {
		t.Fatal(err)
	}
	digest := sha256.Sum256(data)
	if record.Version != 1 || record.Path != "Photos/DCIM/Camera/IMG_1001.jpg" || record.OriginalName != "IMG_1001.jpg" ||
		record.SourceFolder != "DCIM/Camera" || record.MimeType != "image/jpeg" || record.Bytes != int64(len(data)) ||
		record.ModifiedMS != 1700000000000 || record.TakenMS != 1699999999000 || record.SHA256 != hex.EncodeToString(digest[:]) {
		t.Fatalf("portable metadata did not preserve source fields: %+v", record)
	}
	result, err = uploadBackupMediaMetadata(b, input, "Photos/DCIM/Camera/IMG_1001.jpg", "", int64(len(data)), 1700000000000, metadata)
	if err != nil || !strings.Contains(result, `"skipped":true`) {
		t.Fatalf("identical backup was not idempotent: %s %v", result, err)
	}
	files, _ = filepath.Glob(filepath.Join(fs.root, "Photos", "DCIM", "Camera", ".mynas-metadata", "*.json"))
	if len(files) != 1 {
		t.Fatalf("idempotent upload duplicated metadata records: %d", len(files))
	}
}

func TestBackupEnsureMetadataLazilyIndexesExistingBytesWithoutReupload(t *testing.T) {
	fs := &diskBackupFS{root: t.TempDir()}
	if err := os.MkdirAll(fs.p("Photos/DCIM"), 0700); err != nil {
		t.Fatal(err)
	}
	original := []byte("old completed media bytes with embedded metadata")
	if err := os.WriteFile(fs.p("Photos/DCIM/IMG_0001.jpg"), original, 0600); err != nil {
		t.Fatal(err)
	}
	b := &backupSession{fs: fs}
	const id = "lazy-metadata-fixture"
	backupMu.Lock()
	backups[id] = b
	backupMu.Unlock()
	defer BackupStop(id)
	metadata := `{"originalName":"IMG_0001.jpg","sourceFolder":"DCIM","mimeType":"image/jpeg","takenMillis":1699999999000}`
	wrote, err := BackupEnsureMetadata(id, "Photos/DCIM/IMG_0001.jpg", metadata)
	if err != nil || !wrote {
		t.Fatalf("legacy metadata was not added lazily: wrote=%v err=%v", wrote, err)
	}
	wrote, err = BackupEnsureMetadata(id, "Photos/DCIM/IMG_0001.jpg", metadata)
	if err != nil || wrote {
		t.Fatalf("metadata ensure was not idempotent: wrote=%v err=%v", wrote, err)
	}
	actual, err := os.ReadFile(fs.p("Photos/DCIM/IMG_0001.jpg"))
	if err != nil || !bytes.Equal(actual, original) {
		t.Fatal("lazy metadata operation changed existing media", err)
	}
	data, err := os.ReadFile(fs.p(portableMetadataPath("Photos/DCIM/IMG_0001.jpg")))
	if err != nil {
		t.Fatal("portable metadata record missing", err)
	}
	var record portableBackupMetadata
	if err = json.Unmarshal(data, &record); err != nil || record.OriginalName != "IMG_0001.jpg" || record.SourceFolder != "DCIM" || record.MimeType != "image/jpeg" {
		t.Fatalf("lazy metadata record invalid: %+v %v", record, err)
	}
}

func TestPortableMetadataSameContentKeepsFirstSnapshotAndRejectsDifferentHash(t *testing.T) {
	fs := &diskBackupFS{root: t.TempDir()}
	record := portableBackupMetadata{Version: 1, Path: "Photos/IMG_1.jpg", OriginalName: "IMG_1.jpg", SourceFolder: "DCIM", MimeType: "image/jpeg", Bytes: 3, ModifiedMS: 1700000000000, TakenMS: 1699999999000, OriginalLocation: false, SHA256: "same-hash"}
	if err := writePortableBackupMetadata(fs, record); err != nil {
		t.Fatal(err)
	}
	updated := record
	updated.TakenMS = 1700000000000
	updated.OriginalLocation = true
	if err := writePortableBackupMetadata(fs, updated); err != nil {
		t.Fatalf("same-content metadata should be idempotent: %v", err)
	}
	data, err := os.ReadFile(fs.p(portableMetadataPath(record.Path)))
	if err != nil {
		t.Fatal(err)
	}
	var stored portableBackupMetadata
	if err = json.Unmarshal(data, &stored); err != nil {
		t.Fatal(err)
	}
	if stored.TakenMS != record.TakenMS || stored.OriginalLocation != record.OriginalLocation {
		t.Fatal("existing metadata snapshot was unexpectedly overwritten", stored)
	}
	updated.SHA256 = "different-hash"
	if err := writePortableBackupMetadata(fs, updated); err == nil {
		t.Fatal("different media hash overwrote metadata")
	}
}

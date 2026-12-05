package nasnet

import (
	"bytes"
	"context"
	"encoding/binary"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

func (f *diskBackupFS) Remove(p string) error { return os.Remove(f.p(p)) }
func rangeFixture(t *testing.T, n int) (*os.File, []byte, *diskBackupFS) {
	t.Helper()
	data := patternedData(n)
	p := filepath.Join(t.TempDir(), "source.jpg")
	if err := os.WriteFile(p, data, 0600); err != nil {
		t.Fatal(err)
	}
	f, err := os.Open(p)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { f.Close() })
	return f, data, &diskBackupFS{root: t.TempDir()}
}
func seedCheckpoint(t *testing.T, fs *diskBackupFS, source *os.File, target string, data []byte, seed, committed int64, tail []byte) {
	t.Helper()
	before, _ := source.Stat()
	key := rangeIdentity(target, before, 0)
	if err := os.WriteFile(fs.p(rangePartialPath(target)), data, 0600); err != nil {
		t.Fatal(err)
	}
	raw := rangeHeader(int64(len(data)), seed, key)
	if committed > seed {
		raw = append(raw, rangeRecord(committed, 1, key)...)
	}
	raw = append(raw, tail...)
	if err := os.WriteFile(fs.p(rangeJournalPath(target)), raw, 0600); err != nil {
		t.Fatal(err)
	}
}
func assertRangeResult(t *testing.T, fs *diskBackupFS, target string, data []byte) {
	t.Helper()
	got, err := os.ReadFile(fs.p(target))
	if err != nil || !bytes.Equal(got, data) {
		t.Fatal("range backup differs", err)
	}
	for _, p := range []string{rangePartialPath(target), rangeJournalPath(target), backupPartialPath(target)} {
		if _, err := os.Stat(fs.p(p)); !os.IsNotExist(err) {
			t.Fatal("left staging file after publish", p, err)
		}
	}
}
func TestRangeResumeNeverTreatsSparseEOFAsCompletedPrefix(t *testing.T) {
	SetTransferParallelism(4)
	defer SetTransferParallelism(2)
	source, data, fs := rangeFixture(t, 20*rangeChunkSize+31)
	target := "photo.jpg"
	holes := make([]byte, len(data))
	copy(holes[len(holes)-256:], data[len(data)-256:])
	seedCheckpoint(t, fs, source, target, holes, 0, 0, []byte{1, 2, 3, 4})
	b := &backupSession{ctx: context.Background(), ranges: true, fs: fs}
	if _, err := uploadBackupSource(b, source, target, int64(len(data))); err != nil {
		t.Fatal(err)
	}
	assertRangeResult(t, fs, target, data)
}
func TestRangeResumeDropsTornRecordAndUncommittedTail(t *testing.T) {
	SetTransferParallelism(4)
	defer SetTransferParallelism(2)
	source, data, fs := rangeFixture(t, 24*rangeChunkSize+7)
	target := "photo.jpg"
	partial := make([]byte, len(data))
	copy(partial[:rangeWindowSize], data[:rangeWindowSize])
	copy(partial[len(partial)-256:], data[len(data)-256:])
	seedCheckpoint(t, fs, source, target, partial, 0, rangeWindowSize, []byte{9, 8, 7, 6, 5})
	b := &backupSession{ctx: context.Background(), ranges: true, fs: fs}
	if _, err := uploadBackupSource(b, source, target, int64(len(data))); err != nil {
		t.Fatal(err)
	}
	assertRangeResult(t, fs, target, data)
}
func TestOldSequentialPartialMigratesAndKeepsItsPrefix(t *testing.T) {
	SetTransferParallelism(4)
	defer SetTransferParallelism(2)
	source, data, fs := rangeFixture(t, 8*rangeChunkSize+5)
	target := "photo.jpg"
	seed := int64(3*rangeChunkSize + 17)
	if err := os.WriteFile(fs.p(backupPartialPath(target)), data[:seed], 0600); err != nil {
		t.Fatal(err)
	}
	b := &backupSession{ctx: context.Background(), ranges: true, fs: fs}
	before, _ := source.Stat()
	if err := copyBackupRanges(b, source, target, before, 0); err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(fs.p(rangeJournalPath(target)))
	if err != nil || int64(binary.LittleEndian.Uint64(raw[24:])) != seed {
		t.Fatal("migration lost old checkpoint", err)
	}
	got, _ := os.ReadFile(fs.p(rangePartialPath(target)))
	if !bytes.Equal(got, data) {
		t.Fatal("migration changed prefix")
	}
	if _, err := os.Stat(fs.p(backupPartialPath(target))); !os.IsNotExist(err) {
		t.Fatal("old serial partial not migrated")
	}
}

type failedRangeFS struct {
	*diskBackupFS
	fail bool
	tail chan struct{}
	once sync.Once
}
type failedRangeFile struct {
	*os.File
	owner *failedRangeFS
}

func (f *failedRangeFS) OpenFile(p string, flags int, mode os.FileMode) (backupFile, error) {
	file, err := os.OpenFile(f.p(p), flags, mode)
	if err != nil {
		return nil, err
	}
	if strings.HasSuffix(p, ".seg.part") && f.fail {
		return &failedRangeFile{file, f}, nil
	}
	return file, nil
}
func (f *failedRangeFile) WriteAt(p []byte, off int64) (int, error) {
	if off == rangeWindowSize+2*rangeChunkSize {
		select {
		case <-f.owner.tail:
		case <-time.After(3 * time.Second):
			return 0, errors.New("tail did not run")
		}
		return 0, errors.New("simulated network interruption")
	}
	n, err := f.File.WriteAt(p, off)
	if off >= rangeWindowSize+3*rangeChunkSize {
		f.owner.once.Do(func() { close(f.owner.tail) })
	}
	return n, err
}
func TestInterruptedRangesResumeAfterOnlyDurableWindow(t *testing.T) {
	SetTransferParallelism(4)
	defer SetTransferParallelism(2)
	source, data, disk := rangeFixture(t, 24*rangeChunkSize+11)
	fs := &failedRangeFS{diskBackupFS: disk, fail: true, tail: make(chan struct{})}
	target := "photo.jpg"
	b := &backupSession{ctx: context.Background(), ranges: true, fs: fs}
	if _, err := uploadBackupSource(b, source, target, int64(len(data))); err == nil {
		t.Fatal("interruption not propagated")
	}
	info, _ := os.Stat(fs.p(rangePartialPath(target)))
	if info.Size() <= rangeWindowSize+2*rangeChunkSize {
		t.Fatal("fixture did not extend past the missing range")
	}
	raw, _ := os.ReadFile(fs.p(rangeJournalPath(target)))
	before, _ := source.Stat()
	prefix, _, valid := parseRangeJournal(raw, int64(len(data)), info.Size(), rangeIdentity(target, before, 0))
	if !valid || prefix != rangeWindowSize {
		t.Fatal("uncommitted range was counted", prefix, valid)
	}
	fs.fail = false
	if _, err := uploadBackupSource(b, source, target, int64(len(data))); err != nil {
		t.Fatal(err)
	}
	assertRangeResult(t, disk, target, data)
}
func TestChangedSourceOrMissingJournalRestartsSafely(t *testing.T) {
	SetTransferParallelism(4)
	defer SetTransferParallelism(2)
	for _, missing := range []bool{false, true} {
		t.Run(map[bool]string{false: "changed-source", true: "missing-journal"}[missing], func(t *testing.T) {
			source, data, fs := rangeFixture(t, 20*rangeChunkSize+1)
			target := "photo.jpg"
			seedCheckpoint(t, fs, source, target, data, 0, rangeWindowSize, nil)
			if missing {
				if err := os.Remove(fs.p(rangeJournalPath(target))); err != nil {
					t.Fatal(err)
				}
				if err := os.WriteFile(fs.p(rangePartialPath(target)), make([]byte, len(data)), 0600); err != nil {
					t.Fatal(err)
				}
			} else {
				data[0] ^= 0xff
				if err := os.WriteFile(source.Name(), data, 0600); err != nil {
					t.Fatal(err)
				}
				stamp := time.Now().Add(2 * time.Second)
				if err := os.Chtimes(source.Name(), stamp, stamp); err != nil {
					t.Fatal(err)
				}
			}
			b := &backupSession{ctx: context.Background(), ranges: true, fs: fs}
			if _, err := uploadBackupSource(b, source, target, int64(len(data))); err != nil {
				t.Fatal(err)
			}
			assertRangeResult(t, fs, target, data)
		})
	}
}

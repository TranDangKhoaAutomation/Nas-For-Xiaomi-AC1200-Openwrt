package nasnet

import (
	"context"
	"errors"
	"os"
	"strings"
	"sync"
	"testing"
)

type syncOrderFS struct {
	*diskBackupFS
	mu                                                 sync.Mutex
	dataSynced, journalSynced, legacySynced, migration bool
}
type syncOrderFile struct {
	*os.File
	owner *syncOrderFS
	kind  string
}

func (f *syncOrderFS) OpenFile(p string, flags int, mode os.FileMode) (backupFile, error) {
	file, err := os.OpenFile(f.p(p), flags, mode)
	if err != nil {
		return nil, err
	}
	kind := "legacy"
	if strings.HasSuffix(p, ".seg.part") {
		kind = "data"
	} else if strings.HasSuffix(p, ".seg.state") {
		kind = "journal"
	}
	return &syncOrderFile{file, f, kind}, nil
}
func (f *syncOrderFile) Truncate(n int64) error {
	f.owner.mu.Lock()
	if f.kind == "data" {
		f.owner.dataSynced = false
	}
	if f.kind == "journal" {
		f.owner.journalSynced = false
	}
	f.owner.mu.Unlock()
	return f.File.Truncate(n)
}
func (f *syncOrderFile) Sync() error {
	if err := f.File.Sync(); err != nil {
		return err
	}
	f.owner.mu.Lock()
	defer f.owner.mu.Unlock()
	switch f.kind {
	case "data":
		f.owner.dataSynced = true
	case "journal":
		f.owner.journalSynced = true
	case "legacy":
		f.owner.legacySynced = true
	}
	return nil
}
func (f *syncOrderFile) WriteAt(p []byte, off int64) (int, error) {
	f.owner.mu.Lock()
	bad := f.kind == "data" && (!f.owner.dataSynced || !f.owner.journalSynced) || f.kind == "journal" && off == 0 && f.owner.migration && !f.owner.legacySynced
	f.owner.mu.Unlock()
	if bad {
		return 0, errors.New("data/journal durability barrier missing")
	}
	return f.File.WriteAt(p, off)
}
func TestRangeRollbackIsDurableBeforeOutOfOrderWrites(t *testing.T) {
	SetTransferParallelism(4)
	defer SetTransferParallelism(2)
	source, data, disk := rangeFixture(t, 20*rangeChunkSize+1)
	target := "photo.jpg"
	// The journal claims a larger prefix than survived in the data file.
	seedCheckpoint(t, disk, source, target, data, 0, rangeWindowSize, nil)
	if err := os.Truncate(disk.p(rangePartialPath(target)), 8*rangeChunkSize); err != nil {
		t.Fatal(err)
	}
	fs := &syncOrderFS{diskBackupFS: disk}
	b := &backupSession{ctx: context.Background(), ranges: true, fs: fs}
	if _, err := uploadBackupSource(b, source, target, int64(len(data))); err != nil {
		t.Fatal(err)
	}
	assertRangeResult(t, disk, target, data)
}
func TestRangeMigrationFlushesLegacyBeforeAttestingToSeed(t *testing.T) {
	SetTransferParallelism(4)
	defer SetTransferParallelism(2)
	source, data, disk := rangeFixture(t, 8*rangeChunkSize+1)
	target := "photo.jpg"
	if err := os.WriteFile(disk.p(backupPartialPath(target)), data[:2*rangeChunkSize], 0600); err != nil {
		t.Fatal(err)
	}
	fs := &syncOrderFS{diskBackupFS: disk, migration: true}
	b := &backupSession{ctx: context.Background(), ranges: true, fs: fs}
	if _, err := uploadBackupSource(b, source, target, int64(len(data))); err != nil {
		t.Fatal(err)
	}
	assertRangeResult(t, disk, target, data)
}

package nasnet

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/binary"
	"fmt"
	"hash/crc32"
	"io"
	"os"
	"strings"
)

const rangeWindowSize int64 = 16 * 1024 * 1024
const rangeHeaderSize = 80
const rangeRecordSize = 16

var rangeMagic = []byte("MYNASR1\x00")

type rangeBackupFile interface {
	backupFile
	io.ReaderAt
	io.WriterAt
	Truncate(int64) error
}

func rangePartialPath(target string) string {
	return strings.TrimSuffix(backupPartialPath(target), ".part") + ".seg.part"
}
func rangeJournalPath(target string) string {
	return strings.TrimSuffix(backupPartialPath(target), ".part") + ".seg.state"
}
func rangeIdentity(target string, source os.FileInfo, modified int64) [32]byte {
	return sha256.Sum256([]byte(fmt.Sprintf("%s\n%d\n%d\n%d", target, source.Size(), source.ModTime().UnixNano(), modified)))
}
func rangeHeader(size, seed int64, identity [32]byte) []byte {
	h := make([]byte, rangeHeaderSize)
	copy(h, rangeMagic)
	binary.LittleEndian.PutUint64(h[8:], uint64(size))
	binary.LittleEndian.PutUint64(h[16:], uint64(rangeWindowSize))
	binary.LittleEndian.PutUint64(h[24:], uint64(seed))
	copy(h[32:64], identity[:])
	binary.LittleEndian.PutUint32(h[64:], crc32.ChecksumIEEE(h[:64]))
	return h
}
func rangeRecord(end int64, sequence int, identity [32]byte) []byte {
	r := make([]byte, rangeRecordSize)
	binary.LittleEndian.PutUint64(r, uint64(end))
	binary.LittleEndian.PutUint32(r[8:], uint32(sequence))
	check := append(append([]byte{}, identity[:]...), r[:12]...)
	binary.LittleEndian.PutUint32(r[12:], crc32.ChecksumIEEE(check))
	return r
}
func parseRangeJournal(raw []byte, size, dataSize int64, identity [32]byte) (prefix int64, records int, valid bool) {
	if len(raw) < rangeHeaderSize || !bytes.Equal(raw[:8], rangeMagic) {
		return
	}
	seed := int64(binary.LittleEndian.Uint64(raw[24:]))
	if seed < 0 || seed > size || seed > dataSize || !bytes.Equal(raw[:rangeHeaderSize], rangeHeader(size, seed, identity)) {
		return
	}
	prefix, valid = seed, true
	for position := rangeHeaderSize; position+rangeRecordSize <= len(raw); position += rangeRecordSize {
		end := size
		if size-prefix > rangeWindowSize {
			end = prefix + rangeWindowSize
		}
		if end == prefix || end > dataSize || !bytes.Equal(raw[position:position+rangeRecordSize], rangeRecord(end, records+1, identity)) {
			break
		}
		prefix = end
		records++
	}
	return
}
func writeRangeHeader(journal rangeBackupFile, size, seed int64, identity [32]byte) error {
	if err := journal.Truncate(0); err != nil {
		return err
	}
	h := rangeHeader(size, seed, identity)
	n, err := journal.WriteAt(h, 0)
	if err != nil {
		return err
	}
	if n != len(h) {
		return io.ErrShortWrite
	}
	return journal.Sync()
}

// The append-only journal is persisted AFTER data.Sync(). A torn/missing journal
// never makes a sparse partial's length count as completed source bytes.
func copyBackupRanges(b *backupSession, source *os.File, target string, before os.FileInfo, modified int64) (err error) {
	size := before.Size()
	identity := rangeIdentity(target, before, modified)
	partial, journalPath := rangePartialPath(target), rangeJournalPath(target)
	journalFile, err := b.fs.OpenFile(journalPath, os.O_CREATE|os.O_RDWR, 0600)
	if err != nil {
		return err
	}
	defer journalFile.Close()
	journal, ok := journalFile.(rangeBackupFile)
	if !ok {
		return fmt.Errorf("Nguồn lưu không hỗ trợ mốc truyền theo đoạn")
	}
	// Migrate an old sequential prefix without retransmitting it. Persist its
	// identity/seed BEFORE rename, so a crash between these steps is recoverable.
	if _, e := b.fs.Stat(partial); os.IsNotExist(e) {
		if old, e := b.fs.Stat(backupPartialPath(target)); e == nil && !old.IsDir() && old.Size() <= size {
			// The old sequential writer may have stopped before its final Flush.
			// Make that prefix durable before the new journal can attest to it.
			previous, e := b.fs.OpenFile(backupPartialPath(target), os.O_RDWR, 0600)
			if e != nil {
				return e
			}
			flushErr := previous.Sync()
			closeErr := previous.Close()
			if flushErr != nil {
				return flushErr
			}
			if closeErr != nil {
				return closeErr
			}
			if err = writeRangeHeader(journal, size, old.Size(), identity); err != nil {
				return err
			}
			if err = b.fs.Rename(backupPartialPath(target), partial); err != nil {
				return err
			}
		} else if e != nil && !os.IsNotExist(e) {
			return e
		}
	} else if e != nil {
		return e
	}
	dataFile, err := b.fs.OpenFile(partial, os.O_CREATE|os.O_RDWR, 0600)
	if err != nil {
		return err
	}
	defer dataFile.Close()
	data, ok := dataFile.(rangeBackupFile)
	if !ok {
		return fmt.Errorf("Ổ đích không hỗ trợ ghi từng đoạn")
	}
	info, err := data.Stat()
	if err != nil {
		return err
	}
	state, err := journal.Stat()
	if err != nil {
		return err
	}
	prefix, records, valid := int64(0), 0, false
	maxJournal := int64(rangeHeaderSize) + ((size/rangeWindowSize)+2)*rangeRecordSize
	if state.Size() >= rangeHeaderSize && state.Size() <= maxJournal && state.Size() <= 8*1024*1024 {
		raw := make([]byte, int(state.Size()))
		n, e := journal.ReadAt(raw, 0)
		if e != nil && !(e == io.EOF && n == len(raw)) {
			return e
		}
		if n != len(raw) {
			return io.ErrUnexpectedEOF
		}
		prefix, records, valid = parseRangeJournal(raw, size, info.Size(), identity)
	}
	if !valid {
		if err = data.Truncate(0); err != nil {
			return err
		}
		if err = data.Sync(); err != nil {
			return err
		}
		if err = writeRangeHeader(journal, size, 0, identity); err != nil {
			return err
		}
	} else {
		// Drop uncommitted ranges, even if a later write extended EOF to full size.
		if err = data.Truncate(prefix); err != nil {
			return err
		}
		if err = data.Sync(); err != nil {
			return err
		}
		if err = journal.Truncate(int64(rangeHeaderSize + records*rangeRecordSize)); err != nil {
			return err
		}
		// Persist the rollback before any new out-of-order write can extend EOF.
		if err = journal.Sync(); err != nil {
			return err
		}
	}
	b.done.Store(prefix)
	ctx := b.ctx
	if ctx == nil {
		ctx = context.Background()
	}
	for prefix < size {
		length := rangeWindowSize
		if size-prefix < length {
			length = size - prefix
		}
		if err = copyFileRanges(ctx, data, source, prefix, length, transferParallelism(), func(n int64) { b.done.Add(n) }, b.cancel); err != nil {
			return err
		}
		if err = data.Sync(); err != nil {
			return err
		}
		r := rangeRecord(prefix+length, records+1, identity)
		n, e := journal.WriteAt(r, int64(rangeHeaderSize+records*rangeRecordSize))
		if e != nil {
			return e
		}
		if n != len(r) {
			return io.ErrShortWrite
		}
		if err = journal.Sync(); err != nil {
			return err
		}
		prefix += length
		records++
	}
	after, err := source.Stat()
	if err != nil {
		return err
	}
	if after.Size() != before.Size() || !after.ModTime().Equal(before.ModTime()) {
		return fmt.Errorf("Tệp nguồn đã thay đổi trong lúc sao lưu; sẽ kiểm tra lại phiên bản mới")
	}
	// Explicit close before timestamp/rename also works on servers denying rename
	// while a handle is open. Deferred Close is harmless if called again locally.
	if err = data.Close(); err != nil {
		return err
	}
	return nil
}

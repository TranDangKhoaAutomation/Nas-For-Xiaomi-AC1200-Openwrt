package nasnet

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net"
	"os"
	"path/filepath"
	"strconv"
	"testing"
	"time"

	"github.com/hirochachacha/go-smb2"
)

func TestLoopbackOneFileRangeUploadDownloadBackupAndPipe(t *testing.T) {
	location := os.Getenv("MYNAS_SMB_LOOPBACK_FIXTURE")
	if location == "" {
		t.Skip("No disposable loopback SMB fixture configured")
	}
	raw, err := os.ReadFile(location)
	if err != nil {
		t.Fatal(err)
	}
	var fixture struct {
		User, Password, Share string
		Port                  int
	}
	if err = json.Unmarshal(raw, &fixture); err != nil {
		t.Fatal(err)
	}
	conn, err := net.DialTimeout("tcp", net.JoinHostPort("127.0.0.1", strconv.Itoa(fixture.Port)), 3*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	conn.SetDeadline(time.Now().Add(60 * time.Second))
	ss, err := (&smb2.Dialer{Negotiator: smb2.Negotiator{RequireMessageSigning: true}, Initiator: &smb2.NTLMInitiator{User: fixture.User, Password: fixture.Password}}).Dial(conn)
	if err != nil {
		conn.Close()
		t.Fatal(err)
	}
	fs, err := ss.Mount(fixture.Share)
	if err != nil {
		conn.Close()
		t.Fatal(err)
	}
	filesMu.Lock()
	session, share, socket = ss, fs, conn
	activeHost, activeShare = "127.0.0.1", fixture.Share
	filesMu.Unlock()
	defer Disconnect()
	folder := "NativeOneFileRanges"
	if err = fs.Mkdir(folder, 0700); err != nil {
		t.Fatal(err)
	}
	defer fs.RemoveAll(folder) // Disposable fixture only.
	src := patternedData(8*rangeChunkSize + 271)
	local := t.TempDir()
	source := filepath.Join(local, "source.jpg")
	if err = os.WriteFile(source, src, 0600); err != nil {
		t.Fatal(err)
	}
	for _, lanes := range []int64{1, 4} {
		SetTransferParallelism(lanes)
		dataLanes.mu.Lock()
		dataLanes.peak = 0
		dataLanes.mu.Unlock()
		remote := folder + "/photo-" + strconv.Itoa(int(lanes)) + ".jpg"
		target := filepath.Join(local, "download-"+strconv.Itoa(int(lanes)))
		start := time.Now()
		if err = Upload(source, remote); err != nil {
			t.Fatal("one file upload", lanes, err)
		}
		if err = Download(remote, target); err != nil {
			t.Fatal("one file download", lanes, err)
		}
		got, e := os.ReadFile(target)
		if e != nil || !bytes.Equal(got, src) {
			t.Fatal("one-file bytes differ", e)
		}
		dataLanes.mu.Lock()
		peak := dataLanes.peak
		dataLanes.mu.Unlock()
		if lanes == 1 && peak != 1 || lanes == 4 && peak < 2 {
			t.Fatal("one file did not use requested range concurrency", lanes, peak)
		}
		t.Logf("single file %d lanes, peak=%d, upload+download=%s", lanes, peak, time.Since(start))
	}
	defer SetTransferParallelism(2)
	// A SAF destination may be a pipe: it must receive the original sequence.
	reader, writer, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	defer reader.Close()
	defer writer.Close()
	pipeDone := make(chan []byte, 1)
	go func() { data, _ := io.ReadAll(reader); pipeDone <- data }()
	duplicate, err := duplicateTestDescriptor(writer)
	if err != nil {
		t.Fatal(err)
	}
	if err = DownloadFD(folder+"/photo-4.jpg", int64(duplicate)); err != nil {
		t.Fatal("pipe fallback", err)
	}
	writer.Close()
	select {
	case got := <-pipeDone:
		if !bytes.Equal(got, src) {
			t.Fatal("pipe bytes were reordered")
		}
	case <-time.After(3 * time.Second):
		t.Fatal("pipe writer was not closed")
	}
	// Old contiguous partials upgrade to the journaled representation on SMB.
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	b := &backupSession{ctx: ctx, ranges: true, fs: smbBackupFilesystem{fs.WithContext(ctx)}, cancel: cancel}
	backup := folder + "/backup.jpg"
	if err = fs.WriteFile(backupPartialPath(backup), src[:2*rangeChunkSize+57], 0600); err != nil {
		t.Fatal(err)
	}
	input, err := os.Open(source)
	if err != nil {
		t.Fatal(err)
	}
	defer input.Close()
	if _, err = uploadBackupSource(b, input, backup, int64(len(src))); err != nil {
		t.Fatal("range backup", err)
	}
	got, err := fs.ReadFile(backup)
	if err != nil || !bytes.Equal(got, src) {
		t.Fatal("range SMB resume differs", err)
	}
	if _, err = fs.Stat(rangeJournalPath(backup)); !os.IsNotExist(normalizeBackupStatError(backup, err)) {
		t.Fatal("journal not removed", err)
	}
}

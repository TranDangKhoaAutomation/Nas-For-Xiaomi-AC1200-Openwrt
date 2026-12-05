package nasnet

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/hirochachacha/go-smb2"
)

// The harness binds an authenticated disposable share to 127.0.0.1 only.
func TestLoopbackParallelUploadDownload(t *testing.T) {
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
	if err := json.Unmarshal(raw, &fixture); err != nil {
		t.Fatal(err)
	}
	conn, err := net.DialTimeout("tcp", net.JoinHostPort("127.0.0.1", strconv.Itoa(fixture.Port)), 3*time.Second)
	if err != nil {
		t.Fatal(err)
	}
	conn.SetDeadline(time.Now().Add(40 * time.Second))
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
	folder := "NativeParallelProbe"
	if err := fs.Mkdir(folder, 0700); err != nil {
		t.Fatal(err)
	}
	defer fs.Remove(folder)
	data := bytes.Repeat([]byte("My Nas parallel transfer fixture\n"), 32768)
	local := t.TempDir()
	source := filepath.Join(local, "source")
	if err := os.WriteFile(source, data, 0600); err != nil {
		t.Fatal(err)
	}
	for n := 0; n < 8; n++ {
		defer fs.Remove(fmt.Sprintf("%s/file-%d", folder, n))
	}
	for _, direction := range []string{"upload", "download"} {
		batch, err := BeginTransferBatch()
		if err != nil {
			t.Fatal(err)
		}
		jobs := make(chan int)
		results := make(chan error, 8)
		var wg sync.WaitGroup
		for w := 0; w < 4; w++ {
			wg.Add(1)
			go func() {
				defer wg.Done()
				for n := range jobs {
					remote := fmt.Sprintf("%s/file-%d", folder, n)
					var err error
					if direction == "upload" {
						err = Upload(source, remote)
					} else {
						err = Download(remote, filepath.Join(local, fmt.Sprintf("output-%d", n)))
					}
					results <- err
				}
			}()
		}
		for n := 0; n < 8; n++ {
			jobs <- n
		}
		close(jobs)
		wg.Wait()
		close(results)
		EndTransferBatch(batch)
		for err := range results {
			if err != nil {
				t.Fatal(direction, err)
			}
		}
		if transferred.Load() != int64(len(data)*8) || transferTotal.Load() != int64(len(data)*8) || transferActive.Load() {
			t.Fatal("batch progress lost bytes or did not stop")
		}
	}
	for n := 0; n < 8; n++ {
		got, err := os.ReadFile(filepath.Join(local, fmt.Sprintf("output-%d", n)))
		if err != nil || !bytes.Equal(got, data) {
			t.Fatal("parallel round-trip differs", n, err)
		}
	}
	if err := Upload(source, folder+"/file-0"); err == nil {
		t.Fatal("existing file overwritten")
	}
	batch, err := BeginTransferBatch()
	if err != nil {
		t.Fatal(err)
	}
	CancelTransfer()
	if err := Upload(source, folder+"/cancelled"); err == nil {
		t.Fatal("queued upload escaped cancellation")
	}
	EndTransferBatch(batch)
	entries, err := fs.ReadDir(folder)
	if err != nil {
		t.Fatal(err)
	}
	for _, entry := range entries {
		if strings.HasSuffix(entry.Name(), ".part") || entry.Name() == "cancelled" {
			t.Fatal("left cancelled/temporary file", entry.Name())
		}
	}
}

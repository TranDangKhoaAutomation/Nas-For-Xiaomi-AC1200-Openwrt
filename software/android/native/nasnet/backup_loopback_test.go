package nasnet

import (
	"bytes"
	"encoding/json"
	"net"
	"os"
	"strconv"
	"testing"
	"time"

	"github.com/hirochachacha/go-smb2"
)

// Opt-in interoperability check against a disposable, authenticated loopback
// share. Credentials are generated outside the repository by the QA harness.
func TestLoopbackBackupMedia(t *testing.T) {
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
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(20 * time.Second))
	ss, err := (&smb2.Dialer{Negotiator: smb2.Negotiator{RequireMessageSigning: true}, Initiator: &smb2.NTLMInitiator{User: fixture.User, Password: fixture.Password}}).Dial(conn)
	if err != nil {
		t.Fatal("SMB authentication:", err)
	}
	fs, err := ss.Mount(fixture.Share)
	if err != nil {
		t.Fatal("share mount:", err)
	}
	defer fs.Umount()
	source, data := backupFixture(t)
	b := &backupSession{fs: smbBackupFilesystem{fs}}
	target := "NativeProbe/image_revision.jpg"
	legacy := "NativeProbe/source/2021/04/image_revision.jpg"
	defer func() { fs.Remove(target); fs.Remove("NativeProbe") }()
	stamp := time.Date(2021, 4, 12, 3, 4, 5, 0, time.UTC)
	if _, err = uploadBackupMedia(b, source, target, legacy, int64(len(data)), stamp.UnixMilli()); err != nil {
		t.Fatal("media backup:", err)
	}
	info, err := fs.Stat(target)
	if err != nil || info.Size() != int64(len(data)) || !info.ModTime().Equal(stamp) {
		t.Fatal("SMB size or timestamp differs", err)
	}
	actual, err := fs.ReadFile(target)
	if err != nil || !bytes.Equal(actual, data) {
		t.Fatal("SMB copy differs from original", err)
	}
	result, err := uploadBackupMedia(b, source, target, legacy, int64(len(data)), stamp.UnixMilli())
	if err != nil {
		t.Fatal("second backup:", err)
	}
	var status map[string]any
	if json.Unmarshal([]byte(result), &status) != nil || status["skipped"] != true {
		t.Fatal("completed file was not skipped")
	}
	resumeTarget := "NativeProbe/resumed_revision.jpg"
	partial := backupPartialPath(resumeTarget)
	defer func() { fs.Remove(resumeTarget); fs.Remove(partial) }()
	if err = fs.WriteFile(partial, data[:65536], 0600); err != nil {
		t.Fatal("seed interrupted upload:", err)
	}
	if _, err = uploadBackupMedia(b, source, resumeTarget, "", int64(len(data)), stamp.UnixMilli()); err != nil {
		t.Fatal("resume upload:", err)
	}
	actual, err = fs.ReadFile(resumeTarget)
	if err != nil || !bytes.Equal(actual, data) {
		t.Fatal("SMB resumed bytes differ", err)
	}
}

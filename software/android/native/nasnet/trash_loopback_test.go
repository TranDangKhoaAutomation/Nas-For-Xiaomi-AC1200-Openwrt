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

func TestLoopbackTrashRestoreConflictAndPurge(t *testing.T) {
	location := os.Getenv("MYNAS_SMB_LOOPBACK_FIXTURE")
	if location == "" {
		t.Skip("No disposable loopback SMB fixture configured")
	}
	b, e := os.ReadFile(location)
	if e != nil {
		t.Fatal(e)
	}
	var fixture struct {
		User, Password, Share string
		Port                  int
	}
	if e = json.Unmarshal(b, &fixture); e != nil {
		t.Fatal(e)
	}
	conn, e := net.DialTimeout("tcp", net.JoinHostPort("127.0.0.1", strconv.Itoa(fixture.Port)), 3*time.Second)
	if e != nil {
		t.Fatal(e)
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(30 * time.Second))
	ss, e := (&smb2.Dialer{Negotiator: smb2.Negotiator{RequireMessageSigning: true}, Initiator: &smb2.NTLMInitiator{User: fixture.User, Password: fixture.Password}}).Dial(conn)
	if e != nil {
		t.Fatal(e)
	}
	defer ss.Logoff()
	fs, e := ss.Mount(fixture.Share)
	if e != nil {
		t.Fatal(e)
	}
	defer fs.Umount()
	oldShare, oldHost, oldName := share, activeHost, activeShare
	share, activeHost, activeShare = fs, "loopback-trash-test", fixture.Share
	defer func() { share, activeHost, activeShare = oldShare, oldHost, oldName }()
	const directory = "trash-probe"
	if e = fs.MkdirAll(directory, 0700); e != nil {
		t.Fatal(e)
	}
	defer fs.RemoveAll(directory)
	data := []byte("unique own trash fixture")
	if e = fs.WriteFile(directory+"/photo.jpg", data, 0600); e != nil {
		t.Fatal(e)
	}
	result, e := Trash(directory + "/photo.jpg")
	if e != nil {
		t.Fatal("trash over SMB:", e)
	}
	var record trashRecord
	json.Unmarshal([]byte(result), &record)
	if e = fs.WriteFile(directory+"/photo.jpg", []byte("new file"), 0600); e != nil {
		t.Fatal(e)
	}
	if _, e = TrashRestore(record.ID); e == nil {
		t.Fatal("restore overwrote conflicting original")
	}
	fs.Remove(directory + "/photo.jpg")
	if _, e = TrashRestore(record.ID); e != nil {
		t.Fatal("restore over SMB:", e)
	}
	actual, e := fs.ReadFile(directory + "/photo.jpg")
	if e != nil || !bytes.Equal(actual, data) {
		t.Fatal("restored content changed", e)
	}
	result, e = Trash(directory)
	if e != nil {
		t.Fatal("folder trash:", e)
	}
	json.Unmarshal([]byte(result), &record)
	if _, e = TrashRestore(record.ID); e != nil {
		t.Fatal("restore root-level folder:", e)
	}
	result, e = Trash(directory)
	if e != nil {
		t.Fatal(e)
	}
	json.Unmarshal([]byte(result), &record)
	listed, e := List("")
	if e != nil {
		t.Fatal(e)
	}
	var listing struct{ Entries []struct{ Name string } }
	json.Unmarshal([]byte(listed), &listing)
	for _, entry := range listing.Entries {
		if entry.Name == trashRoot {
			t.Fatal("internal trash exposed in normal listing")
		}
	}
	if e = TrashPurge(record.ID); e != nil {
		t.Fatal("purge over SMB:", e)
	}
	if _, e = fs.Stat(trashRoot + "/" + record.ID); !trashMissing(e) {
		t.Fatal("purged slot retained", e)
	}
}

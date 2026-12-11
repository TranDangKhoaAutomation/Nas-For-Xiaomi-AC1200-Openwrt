package smb2

import (
	"crypto/hmac"
	"crypto/sha256"
	"testing"

	. "github.com/hirochachacha/go-smb2/internal/erref"
	. "github.com/hirochachacha/go-smb2/internal/smb2"
)

func signingTestConn() *conn {
	key := []byte("test-only SMB signing key")
	return &conn{
		requireSigning:      true,
		outstandingRequests: newOutstandingRequests(),
		account:             openAccount(8),
		session: &session{
			sessionId: 0x1234,
			signer:    hmac.New(sha256.New, key),
			verifier:  hmac.New(sha256.New, key),
		},
	}
}

func signingTestResponse(status NtStatus, flags uint32, messageID, asyncID uint64) []byte {
	pkt := make([]byte, 64)
	if status == STATUS_PENDING {
		pkt = make([]byte, 64+8)
		pkt[64] = 9 // SMB2 Error Response StructureSize; ByteCount remains zero.
	}
	p := PacketCodec(pkt)
	p.SetProtocolId()
	p.SetStructureSize()
	p.SetStatus(uint32(status))
	p.SetCommand(SMB2_IOCTL)
	p.SetCreditResponse(1)
	p.SetFlags(flags)
	p.SetMessageId(messageID)
	p.SetAsyncId(asyncID)
	p.SetSessionId(0x1234)
	return pkt
}

func TestTryVerifyAllowsOnlyUnsignedAsyncPending(t *testing.T) {
	conn := signingTestConn()
	tests := []struct {
		name   string
		status NtStatus
		flags  uint32
		async  uint64
		wantOK bool
	}{
		{"async pending with id", STATUS_PENDING, SMB2_FLAGS_SERVER_TO_REDIR | SMB2_FLAGS_ASYNC_COMMAND, 99, true},
		{"async pending without server response flag", STATUS_PENDING, SMB2_FLAGS_ASYNC_COMMAND, 99, false},
		{"pending without async flag", STATUS_PENDING, SMB2_FLAGS_SERVER_TO_REDIR, 99, false},
		{"pending with zero async id", STATUS_PENDING, SMB2_FLAGS_SERVER_TO_REDIR | SMB2_FLAGS_ASYNC_COMMAND, 0, false},
		{"unsigned success", STATUS_SUCCESS, SMB2_FLAGS_SERVER_TO_REDIR, 0, false},
		{"unsigned error", STATUS_ACCESS_DENIED, SMB2_FLAGS_SERVER_TO_REDIR, 0, false},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			pkt := signingTestResponse(tt.status, tt.flags, 7, tt.async)
			err := conn.tryVerify(pkt, false)
			if (err == nil) != tt.wantOK {
				t.Fatalf("tryVerify() error = %v, wantOK %v", err, tt.wantOK)
			}
		})
	}
}

func TestTryVerifyRejectsMalformedPendingBody(t *testing.T) {
	conn := signingTestConn()
	pkt := signingTestResponse(STATUS_PENDING, SMB2_FLAGS_SERVER_TO_REDIR|SMB2_FLAGS_ASYNC_COMMAND, 7, 99)
	pkt[68] = 1 // ByteCount=1, but no error data follows.
	if err := conn.tryVerify(pkt, false); err == nil {
		t.Fatal("malformed pending body accepted")
	}

	pkt = signingTestResponse(STATUS_PENDING, SMB2_FLAGS_SERVER_TO_REDIR|SMB2_FLAGS_ASYNC_COMMAND, 7, 99)
	pkt[68] = 1
	pkt = append(pkt, 0)
	if err := conn.tryVerify(pkt, false); err == nil {
		t.Fatal("pending response with nonzero ByteCount accepted")
	}
}

func TestTryVerifySkipsSignatureProcessingForSignedPending(t *testing.T) {
	conn := signingTestConn()
	pkt := signingTestResponse(STATUS_PENDING, SMB2_FLAGS_SERVER_TO_REDIR|SMB2_FLAGS_ASYNC_COMMAND, 7, 99)
	conn.session.sign(pkt)
	pkt[48] ^= 0xff
	if err := conn.tryVerify(pkt, false); err != nil {
		t.Fatalf("STATUS_PENDING signature processing was not skipped: %v", err)
	}
}

func TestUnknownMessageIDPendingDoesNotGrantCredits(t *testing.T) {
	conn := signingTestConn()
	pkt := signingTestResponse(STATUS_PENDING, SMB2_FLAGS_SERVER_TO_REDIR|SMB2_FLAGS_ASYNC_COMMAND, 0xdead, 99)
	before := len(conn.account.balance)
	if err := conn.tryVerify(pkt, false); err != nil {
		t.Fatalf("well-formed pending signature exception rejected before correlation: %v", err)
	}
	if err := conn.tryHandle(pkt, nil); err == nil {
		t.Fatal("pending response with unknown message ID accepted")
	}
	if got := len(conn.account.balance); got != before {
		t.Fatalf("credit balance changed from %d to %d for unknown message ID", before, got)
	}
}

func TestTryVerifyStillRequiresValidSignatureForFinalAsyncResponse(t *testing.T) {
	conn := signingTestConn()
	pkt := signingTestResponse(STATUS_SUCCESS, SMB2_FLAGS_SERVER_TO_REDIR|SMB2_FLAGS_ASYNC_COMMAND, 7, 99)
	conn.session.sign(pkt)
	if err := conn.tryVerify(pkt, false); err != nil {
		t.Fatalf("valid signed final response rejected: %v", err)
	}
	pkt[64-1] ^= 0x80
	if err := conn.tryVerify(pkt, false); err == nil {
		t.Fatal("tampered signed final response accepted")
	}
}

func TestUnsignedPendingKeepsRequestCorrelatedUntilSignedFinalResponse(t *testing.T) {
	conn := signingTestConn()
	rr := &requestResponse{msgId: 41, creditRequest: 1, recv: make(chan []byte, 1)}
	conn.outstandingRequests.set(rr.msgId, rr)

	pending := signingTestResponse(STATUS_PENDING, SMB2_FLAGS_SERVER_TO_REDIR|SMB2_FLAGS_ASYNC_COMMAND, rr.msgId, 0x9988)
	if err := conn.tryVerify(pending, false); err != nil {
		t.Fatalf("valid unsigned interim response rejected: %v", err)
	}
	if err := conn.tryHandle(pending, nil); err != nil {
		t.Fatalf("interim response dispatch failed: %v", err)
	}
	if rr.asyncId != 0x9988 {
		t.Fatalf("async id = %#x, want %#x", rr.asyncId, uint64(0x9988))
	}
	if _, ok := conn.outstandingRequests.requests[rr.msgId]; !ok {
		t.Fatal("interim response removed outstanding request")
	}

	final := signingTestResponse(STATUS_SUCCESS, SMB2_FLAGS_SERVER_TO_REDIR|SMB2_FLAGS_ASYNC_COMMAND, rr.msgId, rr.asyncId)
	conn.session.sign(final)
	if err := conn.tryVerify(final, false); err != nil {
		t.Fatalf("signed final response rejected: %v", err)
	}
	if err := conn.tryHandle(final, nil); err != nil {
		t.Fatalf("final response dispatch failed: %v", err)
	}
	got := <-rr.recv
	if PacketCodec(got).MessageId() != rr.msgId || PacketCodec(got).AsyncId() != rr.asyncId {
		t.Fatal("final response no longer matches original message and async ids")
	}
}

func TestUnsignedInterimDoesNotMakeUnsignedFinalAcceptable(t *testing.T) {
	conn := signingTestConn()
	rr := &requestResponse{msgId: 55, creditRequest: 1, recv: make(chan []byte, 1)}
	conn.outstandingRequests.set(rr.msgId, rr)
	pending := signingTestResponse(STATUS_PENDING, SMB2_FLAGS_SERVER_TO_REDIR|SMB2_FLAGS_ASYNC_COMMAND, rr.msgId, 0x5678)
	if err := conn.tryVerify(pending, false); err != nil {
		t.Fatal(err)
	}
	if err := conn.tryHandle(pending, nil); err != nil {
		t.Fatal(err)
	}
	final := signingTestResponse(STATUS_SUCCESS, SMB2_FLAGS_SERVER_TO_REDIR|SMB2_FLAGS_ASYNC_COMMAND, rr.msgId, rr.asyncId)
	if err := conn.tryVerify(final, false); err == nil {
		t.Fatal("unsigned final response accepted after unsigned interim response")
	}
}

func TestAsyncFinalMustKeepAsyncFlagAndMatchingID(t *testing.T) {
	tests := []struct {
		name  string
		flags uint32
		async uint64
	}{
		{"async flag omitted", SMB2_FLAGS_SERVER_TO_REDIR, 0x5678},
		{"async id changed", SMB2_FLAGS_SERVER_TO_REDIR | SMB2_FLAGS_ASYNC_COMMAND, 0x9999},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			conn := signingTestConn()
			rr := &requestResponse{msgId: 77, creditRequest: 1, recv: make(chan []byte, 1)}
			conn.outstandingRequests.set(rr.msgId, rr)
			pending := signingTestResponse(STATUS_PENDING, SMB2_FLAGS_SERVER_TO_REDIR|SMB2_FLAGS_ASYNC_COMMAND, rr.msgId, 0x5678)
			if err := conn.tryVerify(pending, false); err != nil {
				t.Fatal(err)
			}
			if err := conn.tryHandle(pending, nil); err != nil {
				t.Fatal(err)
			}

			final := signingTestResponse(STATUS_SUCCESS, tt.flags, rr.msgId, tt.async)
			conn.session.sign(final)
			if err := conn.tryVerify(final, false); err != nil {
				t.Fatalf("signed final packet should pass signature verification: %v", err)
			}
			creditsBefore := len(conn.account.balance)
			if err := conn.tryHandle(final, nil); err != nil {
				t.Fatalf("dispatcher should report the mismatch through the request: %v", err)
			}
			if rr.err == nil {
				t.Fatal("mismatched final async response accepted")
			}
			if got := len(conn.account.balance); got != creditsBefore {
				t.Fatalf("mismatched final response changed credits: before=%d after=%d", creditsBefore, got)
			}
			if _, ok := <-rr.recv; ok {
				t.Fatal("mismatched final response delivered to request")
			}
		})
	}
}

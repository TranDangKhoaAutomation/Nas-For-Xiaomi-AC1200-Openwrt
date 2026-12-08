package nasnet

import (
	"testing"

	"tailscale.com/ipn/ipnstate"
	"tailscale.com/tailcfg"
)

func TestTailnetScopeStableAndAccountSpecific(t *testing.T) {
	status := &ipnstate.Status{BackendState: "Running", CurrentTailnet: &ipnstate.TailnetStatus{Name: "Example.Tailnet"}, Self: &ipnstate.PeerStatus{UserID: tailcfg.UserID(42)}}
	want := tailnetScope(status)
	if want == "" {
		t.Fatal("running authenticated identity should have a scope")
	}
	if len(want) != 64 || want == "Example.Tailnet" {
		t.Fatalf("scope should be an opaque SHA-256 hex value, got %q", want)
	}
	if got := tailnetScope(status); got != want {
		t.Fatalf("scope changed for same identity: %q != %q", got, want)
	}

	otherTailnet := *status
	tailnet := *status.CurrentTailnet
	tailnet.Name = "other.tailnet"
	otherTailnet.CurrentTailnet = &tailnet
	if got := tailnetScope(&otherTailnet); got == want {
		t.Fatal("different tailnet must have a different scope")
	}

	otherUser := *status
	self := *status.Self
	self.UserID = tailcfg.UserID(43)
	otherUser.Self = &self
	if got := tailnetScope(&otherUser); got == want {
		t.Fatal("different authenticated user must have a different scope")
	}
}

func TestTailnetScopeUnavailableWithoutAuthenticatedIdentity(t *testing.T) {
	for name, status := range map[string]*ipnstate.Status{
		"nil status":           nil,
		"not running":          {BackendState: "NeedsLogin", CurrentTailnet: &ipnstate.TailnetStatus{Name: "example"}, Self: &ipnstate.PeerStatus{UserID: 42}},
		"missing tailnet":      {BackendState: "Running", Self: &ipnstate.PeerStatus{UserID: 42}},
		"missing tailnet name": {BackendState: "Running", CurrentTailnet: &ipnstate.TailnetStatus{}, Self: &ipnstate.PeerStatus{UserID: 42}},
		"missing self":         {BackendState: "Running", CurrentTailnet: &ipnstate.TailnetStatus{Name: "example"}},
		"zero user id":         {BackendState: "Running", CurrentTailnet: &ipnstate.TailnetStatus{Name: "example"}, Self: &ipnstate.PeerStatus{}},
	} {
		t.Run(name, func(t *testing.T) {
			if got := tailnetScope(status); got != "" {
				t.Fatalf("expected empty scope for unavailable identity, got %q", got)
			}
		})
	}
}

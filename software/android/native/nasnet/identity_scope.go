package nasnet

import (
	"crypto/sha256"
	"encoding/hex"
	"strconv"
	"strings"

	"tailscale.com/ipn/ipnstate"
)

// tailnetScope returns a stable opaque identifier only when the authenticated
// tailnet and the current user's ID are both known. It never returns either
// source value or an email address.
func tailnetScope(status *ipnstate.Status) string {
	if status == nil || status.BackendState != "Running" || status.CurrentTailnet == nil || status.Self == nil {
		return ""
	}
	name := strings.TrimSpace(status.CurrentTailnet.Name)
	if name == "" || status.Self.UserID == 0 {
		return ""
	}
	identity := name + "\x00" + strconv.FormatInt(int64(status.Self.UserID), 10)
	sum := sha256.Sum256([]byte(identity))
	return hex.EncodeToString(sum[:])
}

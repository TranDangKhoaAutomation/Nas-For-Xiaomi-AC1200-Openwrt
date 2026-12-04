package nasnet

import (
	"context"
	"net"
	"time"
)

// Stop cancelled I/O, explicitly release SMB trees/sessions on the server,
// then close TCP. A tsnet socket close alone need not promptly reach a peer
// after a mobile network change; LOGOFF prevents orphaned file locks.
func closeSMBSession(conn net.Conn, cancel context.CancelFunc,
	unmount, logoff func(context.Context) error) {
	if cancel != nil {
		cancel()
	}
	ctx, stop := context.WithTimeout(context.Background(), 3*time.Second)
	defer stop()
	if conn != nil {
		conn.SetDeadline(time.Now().Add(3 * time.Second))
		defer conn.Close()
	}
	if unmount != nil {
		_ = unmount(ctx)
	}
	if logoff != nil {
		_ = logoff(ctx)
	}
}

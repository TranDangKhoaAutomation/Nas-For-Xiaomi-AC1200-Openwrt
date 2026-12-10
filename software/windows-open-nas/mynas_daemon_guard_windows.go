//go:build windows
package main

import (
 "errors"
 "golang.org/x/sys/windows"
 "golang.org/x/sys/windows/svc"
 "golang.org/x/sys/windows/svc/mgr"
)

// MyNas never shares the original Tailscale adapter/routes. If the other
// Windows service is restarted, relinquish our own routes and stop cleanly.
func mynasLegacyVPNActive() bool {
 m,err:=mgr.Connect()
 if err!=nil{return true}
 defer m.Disconnect()
 s,err:=m.OpenService("Tailscale")
 if errors.Is(err,windows.ERROR_SERVICE_DOES_NOT_EXIST){return false}
 if err!=nil{return true}
 defer s.Close()
 st,err:=s.Query()
 return err!=nil||st.State!=svc.Stopped
}

//go:build windows
// MyNas network installer: uses only compiled-in payloads and fixed paths.
// Run with Windows elevation. Never accepts source or destination paths from callers.
package main

import (
 "crypto/sha256"
 "embed"
 "encoding/hex"
 "encoding/json"
 "errors"
 "fmt"
 "os"
 "path/filepath"
 "strings"
 "time"
 "unsafe"

 "golang.org/x/sys/windows"
 "golang.org/x/sys/windows/svc"
 "golang.org/x/sys/windows/svc/mgr"
)

//go:embed payload/*
var payload embed.FS

const serviceName = "MyNasNetwork"
const daemonName = "MyNasNetwork.exe"

type FileRecord struct {
 SHA256 string `json:"sha256"`
 Bytes int64 `json:"bytes"`
}
type Manifest struct {
 Service string `json:"service"`
 Files map[string]FileRecord `json:"files"`
}
var files = []string{daemonName, "MyNasNetCtl.exe", "wintun.dll", "WINTUN-LICENSE.txt", "NETWORK-LICENSES.txt"}

func protectedDirectory(path string, readUsers bool) error {
 p, err := windows.UTF16PtrFromString(path)
 if err != nil { return err }
 sddl := "O:BAG:BAD:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"
 if readUsers { sddl += "(A;OICI;GRGX;;;BU)" }
 sd, err := windows.SecurityDescriptorFromString(sddl)
 if err != nil { return err }
 attr := windows.SecurityAttributes{Length: uint32(unsafe.Sizeof(windows.SecurityAttributes{})), SecurityDescriptor: sd}
 if err = windows.CreateDirectory(p, &attr); err != nil && !errors.Is(err, windows.ERROR_ALREADY_EXISTS) {
  return err
 }
 attrs, err := windows.GetFileAttributes(p)
 if err != nil { return err }
 if attrs & windows.FILE_ATTRIBUTE_DIRECTORY == 0 || attrs & windows.FILE_ATTRIBUTE_REPARSE_POINT != 0 {
  return errors.New("installation directory is not an ordinary directory")
 }
 // Refuse existing directories with any unexpected access grant, including
 // inherited writable ACLs. Never take over an untrusted pre-created directory.
 actual, err := windows.GetNamedSecurityInfo(path, windows.SE_FILE_OBJECT,
     windows.OWNER_SECURITY_INFORMATION|windows.DACL_SECURITY_INFORMATION)
 if err != nil { return err }
 owner, _, err := actual.Owner()
 if err != nil { return err }
 if !owner.IsWellKnown(windows.WinLocalSystemSid) && !owner.IsWellKnown(windows.WinBuiltinAdministratorsSid) {
  return errors.New("installation directory not owned by SYSTEM/Administrators")
 }
 acl, _, err := actual.DACL()
 if err != nil || acl == nil { return errors.New("installation directory has no safe DACL") }
 for i:=uint32(0);i<uint32(acl.AceCount);i++ {
  var ace *windows.ACCESS_ALLOWED_ACE
  if err:=windows.GetAce(acl,i,&ace); err!=nil { return err }
  if ace.Header.AceType != windows.ACCESS_ALLOWED_ACE_TYPE {
   return errors.New("unexpected installation directory ACL")
  }
  sid:=(*windows.SID)(unsafe.Pointer(&ace.SidStart))
  if sid.IsWellKnown(windows.WinLocalSystemSid)||sid.IsWellKnown(windows.WinBuiltinAdministratorsSid) { continue }
  // Read/execute access for users is allowed on binaries only; no write,
  // delete, ownership change, DACL change or generic-all permissions.
  if readUsers && sid.IsWellKnown(windows.WinBuiltinUsersSid) &&
      ace.Mask & (windows.GENERIC_WRITE|windows.GENERIC_ALL|windows.DELETE|windows.WRITE_DAC|windows.WRITE_OWNER|0x00000116)==0 { continue }
  return errors.New("unexpected access grant on installation directory")
 }
 return nil
}

func ordinaryFile(path string) (bool,error) {
 p, err:=windows.UTF16PtrFromString(path)
 if err!=nil { return false,err }
 attrs,err:=windows.GetFileAttributes(p)
 if errors.Is(err,windows.ERROR_FILE_NOT_FOUND) { return false,nil }
 if err!=nil { return false,err }
 if attrs&(windows.FILE_ATTRIBUTE_DIRECTORY|windows.FILE_ATTRIBUTE_REPARSE_POINT)!=0 {
  return false,errors.New("unsafe file in installation directory")
 }
 return true,nil
}

func installPayload(dir string) error {
 raw,err:=payload.ReadFile("payload/manifest.json")
 if err!=nil{return err}
 var manifest Manifest
 if err=json.Unmarshal(raw,&manifest);err!=nil{return err}
 if manifest.Service!=serviceName || len(manifest.Files)!=len(files) {return errors.New("invalid payload manifest")}
 for _,name:=range files {
  data,err:=payload.ReadFile("payload/"+name)
  if err!=nil{return err}
  rec,ok:=manifest.Files[name]
  sum:=sha256.Sum256(data)
  if !ok||rec.Bytes!=int64(len(data))||rec.SHA256!=hex.EncodeToString(sum[:]) {
   return fmt.Errorf("payload integrity mismatch: %s",name)
  }
  target:=filepath.Join(dir,name)
  present,err:=ordinaryFile(target)
  if err!=nil{return err}
  if present {
   existing,err:=os.ReadFile(target)
   if err!=nil{return err}
   actual:=sha256.Sum256(existing)
   if actual!=sum {
    return fmt.Errorf("existing network version differs: %s; explicit upgrade required",name)
   }
   continue
  }
  f,err:=os.OpenFile(target,os.O_CREATE|os.O_EXCL|os.O_WRONLY,0644)
  if err!=nil{return err}
  _,writeErr:=f.Write(data)
  closeErr:=f.Close()
  if writeErr!=nil||closeErr!=nil {
   os.Remove(target)
   return errors.Join(writeErr,closeErr)
  }
 }
 return nil
}

func waitState(s *mgr.Service,want svc.State,timeout time.Duration) error {
 end:=time.Now().Add(timeout)
 for time.Now().Before(end) {
  st,err:=s.Query()
  if err!=nil{return err}
  if st.State==want{return nil}
  time.Sleep(250*time.Millisecond)
 }
 return fmt.Errorf("service did not reach %d",want)
}

func openOptional(m *mgr.Mgr,name string)(*mgr.Service,error){
 s,err:=m.OpenService(name)
 if errors.Is(err,windows.ERROR_SERVICE_DOES_NOT_EXIST){return nil,nil}
 return s,err
}

func running(s *mgr.Service)(bool,error){
 if s==nil{return false,nil}
 st,err:=s.Query()
 return st.State!=svc.Stopped,err
}

func ownService(m *mgr.Mgr,dir string)(*mgr.Service,error){
 s,err:=openOptional(m,serviceName)
 if err!=nil{return nil,err}
 target:=filepath.Join(dir,daemonName)
 if s==nil {
  return m.CreateService(serviceName,target,mgr.Config{
   ServiceType:windows.SERVICE_WIN32_OWN_PROCESS,StartType:mgr.StartManual,
   ErrorControl:mgr.ErrorNormal,DisplayName:"MyNas Network Service",
   Description:"MyNas private Windows VPN (Tailscale open-source engine).",
   Dependencies:[]string{"Dnscache","iphlpsvc","netprofm","WinHttpAutoProxySvc"},
  })
 }
 config,err:=s.Config()
 if err!=nil{s.Close();return nil,err}
 if !strings.EqualFold(strings.TrimSpace(config.BinaryPathName),`"`+target+`"`) &&
    !strings.EqualFold(config.BinaryPathName,target) {
  s.Close();return nil,errors.New("existing MyNas service has unexpected executable path")
 }
 return s,nil
}

func startOwn(s *mgr.Service,auto bool) error {
 config,err:=s.Config()
 if err!=nil{return err}
 config.StartType=mgr.StartManual
 if auto{config.StartType=mgr.StartAutomatic}
 if err=s.UpdateConfig(config);err!=nil{return err}
 active,err:=running(s)
 if err!=nil{return err}
 if !active {
  if err=s.Start();err!=nil&&!errors.Is(err,windows.ERROR_SERVICE_ALREADY_RUNNING){return err}
 }
 return waitState(s,svc.Running,45*time.Second)
}

func run(command string) error {
 programFiles,err:=windows.KnownFolderPath(windows.FOLDERID_ProgramFiles,0)
 if err!=nil{return err}
 programData,err:=windows.KnownFolderPath(windows.FOLDERID_ProgramData,0)
 if err!=nil{return err}
 dir:=filepath.Join(programFiles,serviceName)
 stateDir:=filepath.Join(programData,serviceName)
 if err=protectedDirectory(dir,true);err!=nil{return err}
 if err=protectedDirectory(stateDir,false);err!=nil{return err}
 if err=installPayload(dir);err!=nil{return err}
 m,err:=mgr.Connect()
 if err!=nil{return err}
 defer m.Disconnect()
 old,err:=openOptional(m,"Tailscale")
 if err!=nil{return err}
 if old!=nil{defer old.Close()}
 own,err:=ownService(m,dir)
 if err!=nil{return err}
 defer own.Close()
 oldActive,err:=running(old)
 if err!=nil{return err}
 switch command {
 case "install":
  // Do not disturb an existing VPN while installing the app.
  if old!=nil{return nil}
  return startOwn(own,true)
 case "start":
  if oldActive{return errors.New("Tailscale is still running; explicit cutover is required")}
  return startOwn(own,old==nil)
 case "activate":
  // This action is invoked only after the UI explains the cutover and the
  // user consents to UAC. Never alter the other product's startup settings.
  if oldActive {
   if _,err=old.Control(svc.Stop);err!=nil{return err}
   if err=waitState(old,svc.Stopped,45*time.Second);err!=nil{return err}
  }
  if err=startOwn(own,old==nil);err!=nil {
   if oldActive{_ = old.Start()}
   return err
  }
  return nil
 case "rollback":
  // Keep the independent node identity and service files. Restore the other
  // VPN only if it exists; do not delete or copy keys.
  active,err:=running(own)
  if err!=nil{return err}
  if active {
   if _,err=own.Control(svc.Stop);err!=nil{return err}
   if err=waitState(own,svc.Stopped,45*time.Second);err!=nil{return err}
  }
  if old!=nil&&!oldActive{return old.Start()}
  return nil
 default:return errors.New("unknown command")
 }
}

func main(){
 if len(os.Args)!=2 {os.Exit(2)}
 if os.Args[1]!="install"&&os.Args[1]!="start"&&os.Args[1]!="activate"&&os.Args[1]!="rollback" {os.Exit(2)}
 if err:=run(os.Args[1]);err!=nil {
  fmt.Fprintln(os.Stderr,err)
  os.Exit(1)
 }
}

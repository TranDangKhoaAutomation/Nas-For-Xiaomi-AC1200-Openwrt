# My Nas SMB cleanup patch

Base: github.com/hirochachacha/go-smb2 v1.1.0, copied from the verified Go module cache. Upstream LICENSE and source are preserved.

`File.Close` sends SMB CLOSE with an independent five-second cleanup context. Upstream uses the file's original context, which may already have been cancelled when a media request is closed. In that case the server-side file handle can remain open and reject a later delete with a sharing violation. Internal operations retain their original context; read/write permissions and SMB sharing flags are unchanged.

The app additionally revokes only the media URLs/requests belonging to a path being deleted or renamed, waits for their handles to close, and protects active backup writes. No server lock or ACL is forcibly bypassed.

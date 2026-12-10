"""UI functional QA: real Qt signals, isolated fixtures, no production settings.

The opt-in --live test uses the already authenticated Windows SMB session.
Only uniquely created test files/directories and a previously free drive are
modified. No credentials are read or printed, no VPN is disconnected.
"""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch, Mock
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QFileDialog, QInputDialog, QMessageBox

import test_main_window as fixtures
import control_center as cc
import main_window as mw
import open_nas as backend
from files_ui import FilesWidget
from backup_ui import BackupWidget
from folder_sync import sync_pair
import windows_smb as smb
import system_network as vpn

def click_text(parent, text):
    buttons=[b for b in parent.findChildren(QPushButton) if b.text()==text and b.isVisible()]
    assert len(buttons)==1, (text,len(buttons))
    assert buttons[0].isEnabled(), text
    buttons[0].click()

def select_entry(widget,name):
    for i in range(widget.items.count()):
        item=widget.items.item(i)
        if item.data(Qt.ItemDataRole.UserRole)['name']==name:
            widget.items.setCurrentItem(item)
            return item
    raise AssertionError('Expected fixture entry missing: '+name)

def wait(app, condition, seconds=25):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        app.processEvents()
        if condition():
            app.processEvents()
            return
        time.sleep(.01)
    raise AssertionError('UI worker did not complete')

class ButtonAuditTests(unittest.TestCase):
    setUpClass=classmethod(fixtures.MainWindowTests.setUpClass.__func__)
    setUp=fixtures.MainWindowTests.setUp
    close_window=fixtures.MainWindowTests.close_window
    wait_idle=fixtures.MainWindowTests.wait_idle

    def open_page(self,row):
        w=self.window
        w.show()
        self.app.processEvents()
        rect=w.navigation.visualItemRect(w.navigation.item(row))
        QTest.mouseClick(w.navigation.viewport(),Qt.MouseButton.LeftButton,pos=rect.center())
        self.app.processEvents()
        self.assertEqual(w.tabs.currentIndex(),w._nav_order[row])

    def test_sidebar_and_dashboard_buttons(self):
        self.wait_idle()
        for i in range(7):
            self.open_page(i)
        self.open_page(0)
        click_text(self.window,'Xem ổ mạng')
        self.assertEqual(self.window.navigation.currentRow(),1)
        self.open_page(0)
        click_text(self.window,'Quản lý đồng bộ')
        self.assertEqual(self.window.navigation.currentRow(),2)

    def test_connect_save_and_disconnect_buttons(self):
        self.wait_idle()
        self.open_page(5)
        w=self.window
        w.mode.setCurrentIndex(1)
        w.host.setEditText('192.168.1.23')
        w.user.setText('fixture')
        w.password.setText('fixture-only')
        w.remember.setChecked(False)
        w.auto.setChecked(False)
        w.save_connection.click()
        self.assertTrue((Path(self.temp.name)/'desktop-profile.json').is_file())
        w.password.setText('fixture-only')
        w.connect_button.click()
        self.wait_idle()
        self.assertTrue(w.connected)
        self.assertEqual(w.navigation.currentRow(),5)
        self.assertEqual(w.files.share,'Data')
        self.assertEqual(w.backup.share,'Data')
        w.connect_button.click()
        self.wait_idle()
        self.assertFalse(w.connected)
        self.assertEqual(w.files.items.count(),0)

    def test_drive_dialog_refresh_and_management_buttons(self):
        self.wait_idle()
        self.open_page(1)
        c=self.window.control_center
        c.vault=fixtures.FakeVault()
        with patch.object(c,'buttons',return_value=False) as dialog:
            click_text(self.window,'+ Thêm ổ')
            dialog.assert_called_once()
        self.assertEqual(c.drives,[])
        with patch.object(cc,'windows_inventory',return_value=[('X:',r'\\192.168.1.23\Data',1000,300)]):
            click_text(self.window,'Làm mới')
            wait(self.app,lambda:not c.inventory_queue.empty())
            c.tick()
        self.assertEqual(c.inventory_table.rowCount(),1)
        item={'id':'fixture-drive','name':'Fixture','path':r'\\192.168.1.23\Data','letter':'Y:',
              'user':'','auto':False,'remember':False,'vpn_scope':''}
        c.drives.append(item); c.refresh(); c.drive_table.selectRow(0)
        with patch.object(cc,'connect_drive',return_value='Y:') as action:
            click_text(self.window,'Kết nối'); self.wait_idle()
            action.assert_called_once()
        self.assertTrue(c.status[item['id']].startswith('Đã kết nối'))
        with patch.object(cc,'mapped_target',return_value=item['path']),patch.object(cc.os,'startfile') as action:
            click_text(self.window,'Mở ổ');self.wait_idle()
            action.assert_called_once_with('Y:'+chr(92))
        with patch.object(cc,'open_pushd') as action:
            click_text(self.window,'Pushd');self.wait_idle()
            action.assert_called_once_with(item['path'])
        click_text(self.window,'Bật tự kết nối')
        self.assertTrue(item['auto'])
        with patch.object(cc,'disconnect_drive') as action:
            click_text(self.window,'Ngắt ổ');self.wait_idle()
            action.assert_called_once_with('Y:',item['path'])
        self.assertFalse(item['auto'])
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
            click_text(self.window,'Xóa')
        self.assertFalse(c.drives)

    def test_per_row_drive_edit_delete_uses_record_identity(self):
        self.wait_idle()
        self.open_page(1)
        c=self.window.control_center
        first={'id':'first','name':'First','path':r'\\192.168.1.23\Data','letter':'Y:',
               'user':'','remember':False,'auto':False,'vpn_scope':''}
        second=dict(first,id='second',name='Second',path=r'\\192.168.1.23\Photos',letter='X:')
        c.drives.extend([first,second]); c.refresh(); c.drive_table.selectRow(0)
        self.assertEqual(c.drive_table.horizontalHeaderItem(5).text(),'Thao tác')
        cell=c.drive_table.cellWidget(1,5)
        self.assertIsNotNone(cell)
        def edit_dialog(d,form):
            from PySide6.QtWidgets import QLineEdit
            self.assertEqual(d.windowTitle(),'Chỉnh sửa ổ mạng')
            fields=d.findChildren(QLineEdit)
            self.assertEqual(fields[0].text(),'Second')
            fields[0].setText('Renamed')
            return True
        with patch.object(c,'buttons',side_effect=edit_dialog),patch.object(cc,'mapped_target',return_value=''):
            next(b for b in cell.findChildren(QPushButton) if b.text()=='Sửa').click()
        self.assertEqual(len(c.drives),2)
        self.assertEqual(first['name'],'First')
        self.assertEqual(second['name'],'Renamed')
        self.assertEqual(second['id'],'second')
        c.drive_table.selectRow(0)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes),patch.object(cc,'disconnect_drive') as disconnect:
            next(b for b in c.drive_table.cellWidget(1,5).findChildren(QPushButton) if b.text()=='Xóa').click()
            disconnect.assert_not_called()
        self.assertEqual(c.drives,[first])
        self.assertEqual(c.drive_table.cellWidget(0,5).property('recordId'),'first')

    def test_per_row_sync_edit_keeps_baseline_for_same_pair(self):
        self.wait_idle()
        self.open_page(2)
        c=self.window.control_center
        local=Path(self.temp.name)/'sync-fixture'
        local.mkdir()
        item={'id':'task-edit','name':'Original','local':str(local),'remote':r'\\192.168.1.23\Data','mode':'both','minutes':5,'excludes':'','auto':False,'vpn_scope':''}
        c.tasks.append(item); c.refresh()
        self.assertEqual(c.sync_table.horizontalHeaderItem(5).text(),'Thao tác')
        def edit_dialog(d,form):
            from PySide6.QtWidgets import QLineEdit,QSpinBox
            self.assertEqual(d.windowTitle(),'Chỉnh sửa tác vụ đồng bộ')
            d.findChildren(QLineEdit)[0].setText('Updated')
            d.findChildren(QSpinBox)[0].setValue(15)
            return True
        with patch.object(c,'buttons',side_effect=edit_dialog):
            next(b for b in c.sync_table.cellWidget(0,5).findChildren(QPushButton) if b.text()=='Sửa').click()
        self.assertEqual(item['id'],'task-edit')
        self.assertEqual(item['name'],'Updated')
        self.assertEqual(item['minutes'],15)
        self.assertEqual(len(c.tasks),1)
        self.assertTrue(local.is_dir())

    def test_mapped_drive_status_is_independent_of_nas_browser_session(self):
        self.wait_idle()
        c=self.window.control_center
        item={'id':'mapped','name':'NAS','path':r'\\100.114.53.95\DANGKHOA','letter':'Z:',
              'user':'','remember':False,'auto':True,'vpn_scope':'scope','use_nas_session':True}
        c.drives.append(item)
        c.inventory=[('Z:',item['path'],1000,300)]
        c.status[item['id']]='Chờ kết nối NAS đúng phiên'
        c.refresh()
        self.assertFalse(self.window.connected)
        self.assertIn('Đang truy cập',c.drive_table.item(0,4).text())
        c.inventory=[('Z:',item['path'],None,None)]
        c.refresh()
        self.assertIn('Mất kết nối',c.drive_table.item(0,4).text())

    def test_reuse_nas_session_for_drive_without_saved_credentials(self):
        self.wait_idle()
        w=self.window
        c=w.control_center
        w.connected=True
        w.active_host='100.114.53.95'
        w.active_remote=False
        w._active_system_scope='scope'
        w.profile['user']='current'
        item={'id':'reuse','name':'NAS','path':r'\\100.114.53.95\DANGKHOA','letter':'Z:',
              'user':'old-account','remember':True,'auto':False,'vpn_scope':'scope'}
        c.drives.append(item)
        c.refresh()
        c.drive_table.selectRow(0)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes), patch.object(c.vault,'load') as load, patch.object(cc.vpn,'check_unc',return_value=item['path']), patch.object(cc.os.path,'isdir',return_value=True), patch.object(cc,'connect_drive',return_value='Z:') as connect:
            c.map_selected()
            self.wait_idle()
            connect.assert_called_once_with(item['path'],'Z:','','',persistent=False)
            load.assert_not_called()
        self.assertTrue(item['use_nas_session'])
        self.assertEqual(item['user'],'old-account')
        self.assertIn('Đã kết nối',c.status[item['id']])
        w._active_system_scope='other'
        with patch.object(cc,'connect_drive') as connect, patch.object(c.vault,'load') as load:
            c.map_drive(item)
            self.wait_idle()
            connect.assert_not_called()
            load.assert_not_called()
        self.assertIn('Chờ kết nối NAS',c.status[item['id']])

    def test_sync_buttons_use_real_sync_engine_and_preserve_files(self):
        self.wait_idle()
        self.open_page(2)
        c=self.window.control_center
        with patch.object(c,'buttons',return_value=False) as dialog:
            click_text(self.window,'+ Tạo tác vụ đầu tiên')
            dialog.assert_called_once()
        base=Path(self.temp.name)
        local=base/'sync-local';remote=base/'sync-remote'
        local.mkdir();remote.mkdir()
        (local/'up.txt').write_text('upload')
        (remote/'down.txt').write_text('download')
        task={'id':'fixture-task','name':'Fixture','local':str(local),'remote':r'\\192.168.1.23\Data',
              'mode':'both','minutes':5,'excludes':'','auto':False,'vpn_scope':''}
        c.tasks.append(task);c.refresh();c.sync_table.selectRow(0)
        with patch.object(cc.vpn,'check_unc',return_value=str(remote)):
            click_text(self.window,'Đồng bộ ngay');self.wait_idle()
        self.assertEqual((remote/'up.txt').read_text(),'upload')
        self.assertEqual((local/'down.txt').read_text(),'download')
        self.assertEqual(c.results[task['id']]['files'],2)
        click_text(self.window,'Bật lịch')
        self.assertTrue(task['auto'])
        with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
            click_text(self.window,'Xóa')
        self.assertFalse(c.tasks)
        self.assertTrue((remote/'up.txt').is_file())
        self.assertTrue((local/'down.txt').is_file())

    def test_vpn_buttons_use_own_service_and_login_handler(self):
        self.wait_idle()
        self.window.vpn_poll.stop()
        self.open_page(5)
        w=self.window
        w.auto.setChecked(False)
        stopped=vpn.empty('Stopped')
        running={'state':'Running','scope':'c'*64,'ips':['100.100.1.2'],
                 'peers':[{'ip':'100.114.53.95','name':'fixture','online':True}],'url':''}
        with patch.object(vpn,'status',return_value=stopped), patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
            w.mode.setCurrentIndex(2)
            self.wait_idle()
            w.apply_system_state(vpn.empty('Missing'))
            with patch.object(vpn,'install',return_value=stopped) as install:
                w.system_install.click(); self.wait_idle()
                install.assert_called_once()
            self.assertTrue(w.system_connect.isEnabled())
            with patch.object(vpn,'connect',return_value=running) as connect:
                w.system_connect.click();self.wait_idle()
                connect.assert_called_once_with(allow_switch=False)
            self.assertEqual(w._system_state['state'],'Running')
            self.assertTrue(w.system_connect.isEnabled())
            self.assertEqual(w.system_connect.text(),'Ngắt VPN')
            with patch.object(vpn,'disconnect',return_value=stopped) as disconnect:
                w.system_connect.click();self.wait_idle()
                disconnect.assert_called_once()
            self.assertEqual(w._system_state['state'],'Stopped')
            with patch.object(vpn,'status',return_value=running) as status:
                w.system_refresh.click();self.wait_idle()
                status.assert_called_once()
            self.assertEqual(w._system_state['state'],'Running')

    def test_vpn_button_resumes_smb_and_disconnects_independently(self):
        self.wait_idle()
        self.open_page(5)
        w=self.window
        stopped=vpn.empty('Stopped')
        login=vpn.empty('NeedsLogin')
        login['url']='https://login.tailscale.com/test-only'
        host='100.114.53.95'
        scope='c'*64
        running={'state':'Running','scope':scope,'ips':['100.100.1.2'],
                 'peers':[{'ip':host,'name':'NAS','online':True}],'url':''}
        with patch.object(vpn,'status',return_value=stopped):
            w.mode.setCurrentIndex(2)
            self.wait_idle()
        w.host.setEditText(host)
        w.user.setText('nas')
        w.share_hint.setText('Data')
        w.auto.setChecked(False)
        w.remember.setChecked(True)
        w.profile={'host':host,'user':'nas','network_scope':scope,'connection_mode':'system',
                   'share':'Data','remember':True,'auto_connect':False}
        self.vault.values[(scope,host,'nas')]='test-only'
        with patch.object(vpn,'connect',return_value=login) as connect,patch.object(mw.webbrowser,'open') as browser:
            w.system_connect.click()
            self.wait_idle()
            connect.assert_called_once_with(allow_switch=False)
            browser.assert_called_once_with(login['url'])
            self.assertEqual(w.connect_button.text(),'Hủy kết nối')
            self.assertEqual(w.system_connect.text(),'Hủy kết nối VPN')
            self.assertFalse(w.connected)
        self.open_page(1)
        with patch.object(vpn,'require_peer',return_value=running):
            w.apply_system_state(running)
            self.wait_idle()
        self.assertTrue(w.connected)
        self.assertEqual(w.navigation.currentRow(),1)
        self.assertEqual(w.files.share,'Data')
        with patch.object(vpn,'disconnect',return_value=stopped) as disconnect:
            w.connect_button.click()
            self.wait_idle()
            disconnect.assert_not_called()
        self.assertFalse(w.connected)
        self.assertEqual(w._system_state['state'],'Running')
        w.apply_system_state(running)
        self.wait_idle()
        self.assertFalse(w.connected)
        # Explicitly reconnect with the NAS button even though VPN is already running.
        with patch.object(vpn,'require_peer',return_value=running), patch.object(vpn,'connect') as vpn_connect:
            w.connect_button.click()
            self.wait_idle()
            vpn_connect.assert_not_called()
        self.assertTrue(w.connected)
        with patch.object(vpn,'disconnect',return_value=stopped) as disconnect,patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
            self.assertEqual(w.system_connect.text(),'Ngắt VPN')
            w.system_connect.click()
            self.wait_idle()
            disconnect.assert_called_once()
        self.assertFalse(w.connected)
        self.assertEqual(w._system_state['state'],'Stopped')
        self.assertEqual(w.connect_button.text(),'Kết nối NAS')
        with patch.object(vpn,'connect') as connect:
            w.apply_system_state(stopped)
            self.wait_idle()
            connect.assert_not_called()
        # NAS button also starts a stopped VPN, then resumes SMB without navigation.
        self.open_page(2)
        with patch.object(vpn,'connect',return_value=running) as connect, patch.object(vpn,'require_peer',return_value=running):
            w.connect_button.click()
            self.wait_idle()
            connect.assert_called_once_with(allow_switch=False)
        self.assertTrue(w.connected)
        self.assertEqual(w.navigation.currentRow(),2)

    def test_settings_save_and_legacy_transfer_dialog(self):
        self.wait_idle()
        self.open_page(6)
        w=self.window
        w.host.setEditText('192.168.1.23')
        w.startup.setChecked(True)
        with patch.object(backend,'install') as install:
            click_text(w,'Lưu thiết lập')
            install.assert_called_once_with(['192.168.1.23'],True)
        with patch.object(mw.socket,'create_connection') as probe, patch.object(mw.os,'startfile') as explorer:
            click_text(w,'Mở trong File Explorer')
            self.wait_idle()
            probe.assert_called_once_with(('192.168.1.23',445),timeout=3)
            explorer.assert_called_once_with(chr(92)*2+'192.168.1.23','explore')
        click_text(w,'Sao chép ổ mạng…')
        self.assertTrue(w._legacy_transfer.isVisible())
        w._legacy_transfer.reject()
        click_text(w,'Thư viện và giấy phép')
        self.assertTrue(w._license_dialog.isVisible())
        w._license_dialog.close()

def live_buttons(host,share):
    import shutil
    import re
    import uuid
    from network_drives import free_letter, connect_drive, disconnect_drive, mapped_target
    host=smb.valid_host(host)
    if host!='100.114.53.95':
        raise ValueError('Live audit is restricted to the approved NAS address.')
    share=smb.component(share)
    state=vpn.status()
    vpn.require_peer(host,state['scope'])
    app=QApplication.instance() or QApplication([])
    client=smb.WindowsSMB()
    client.host,client.scope,client.shares=host,state['scope'],[smb.component(share)]
    client.call('mount',{'share':share})
    name='mynas-button-audit-'+uuid.uuid4().hex
    root=None
    created_root=False
    success=False
    expected_share=Path('\\\\'+host+'\\'+share)
    def root_is_owned():
        if root is None or not re.fullmatch(r'mynas-button-audit-[0-9a-f]{32}',name):
            return False
        resolved_share=expected_share.resolve(strict=False)
        resolved_root=root.resolve(strict=False)
        return (resolved_root.parent==resolved_share and resolved_root.name==name and
                bool(re.fullmatch(r'mynas-button-audit-[0-9a-f]{32}',resolved_root.name)))
    try:
        root=client.path(name,missing=True)
        if root.exists():
            raise FileExistsError('Generated NAS fixture directory already exists; leaving it untouched.')
        if not root_is_owned():
            raise RuntimeError('Resolved NAS fixture path is outside the selected share; refusing to create it.')
        client.call('mkdir',{'path':name})
        created_root=True
        with tempfile.TemporaryDirectory(prefix='mynas-button-audit-') as temp:
            temp_root=Path(tempfile.gettempdir()).resolve()
            base=Path(temp).resolve()
            if (base.parent!=temp_root or not re.fullmatch(r'mynas-button-audit-[A-Za-z0-9_-]+',base.name)):
                raise RuntimeError('Temporary audit folder is outside the expected OS temp directory.')
            src=base/'fixture.txt';src.write_bytes(b'MyNas button audit\n')
            dst=base/'downloaded.txt'
            # Only the source UI instance is under test, not the installed
            # foreground window. Native SMB I/O uses the real mounted share.
            routed=smb.RoutedClient(embedded=Mock(),native=client)
            routed.native_active=True
            w=FilesWidget(routed)
            w.set_connection(host,[share],share)
            wait(app,lambda:not w.has_active_jobs())
            item=select_entry(w,name)
            w.items.itemDoubleClicked.emit(item)
            wait(app,lambda:not w.has_active_jobs())
            assert w.path==name
            old=w._grid_view;w.view_button.click();assert w._grid_view!=old
            w.refresh_button.click();wait(app,lambda:not w.has_active_jobs())
            with patch.object(QInputDialog,'getText',return_value=('created',True)):
                w.new_action.trigger();wait(app,lambda:not w.has_active_jobs())
            assert (root/'created').is_dir()
            with patch.object(QFileDialog,'getOpenFileNames',return_value=([str(src)],'')):
                w.upload_button.click();wait(app,lambda:not w.has_active_jobs())
            assert (root/'fixture.txt').read_bytes()==src.read_bytes()
            select_entry(w,'fixture.txt')
            with patch.object(QFileDialog,'getSaveFileName',return_value=(str(dst),'')):
                w.download_button.click();wait(app,lambda:not w.has_active_jobs())
            assert dst.read_bytes()==src.read_bytes()
            select_entry(w,'fixture.txt')
            with patch.object(QMessageBox,'information') as info:
                w.info_action.trigger();wait(app,lambda:not w.has_active_jobs())
                assert info.call_count==1
            select_entry(w,'fixture.txt')
            with patch.object(QInputDialog,'getText',return_value=('renamed.txt',True)):
                w.rename_action.trigger();wait(app,lambda:not w.has_active_jobs())
            assert (root/'renamed.txt').is_file() and not (root/'fixture.txt').exists()
            select_entry(w,'renamed.txt')
            with patch.object(QMessageBox,'warning',return_value=QMessageBox.StandardButton.Yes):
                w.delete_action.trigger();wait(app,lambda:not w.has_active_jobs())
            assert not (root/'renamed.txt').exists()
            w.up_button.click();wait(app,lambda:not w.has_active_jobs());assert not w.path
            w.back_button.click();wait(app,lambda:not w.has_active_jobs());assert w.path==name
            w.close()
            print('PASS live file UI: open, view, refresh, mkdir, upload, download, info, rename, delete, up, back',flush=True)
            with patch.dict(os.environ,LOCALAPPDATA=temp,APPDATA=temp),patch.object(backend,'install_dir',return_value=base):
                backup=BackupWidget(routed)
                backup.set_connection(host,share,False)
                source=base/'backup-source';source.mkdir()
                (source/'backup.txt').write_bytes(b'backup fixture')
                backup.source.setText(str(source));backup.destination.setText(name+'/backup')
                with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Yes):
                    backup.start.click()
                    wait(app,lambda:not backup.has_active_jobs(),45)
                assert (root/'backup'/'backup.txt').read_bytes()==b'backup fixture',backup.status.text()
                backup.close()
            print('PASS live backup button: uploaded file verified',flush=True)
            a=base/'sync';b=root/'sync';a.mkdir();b.mkdir()
            (a/'upload.txt').write_text('up');(b/'download.txt').write_text('down')
            res=sync_pair(a,b,base/'state.json')
            assert res['files']==2 and not res['errors'] and not res['conflicts'],res
            assert (a/'download.txt').read_text()=='down' and (b/'upload.txt').read_text()=='up'
            assert sync_pair(a,b,base/'state.json')['files']==0
            print('PASS live two-way sync: both directions and unchanged scan',flush=True)
            unc=chr(92)*2+host+chr(92)+share
            letter=free_letter()
            try:
                assert connect_drive(unc,letter,persistent=False)==letter
                assert mapped_target(letter).casefold()==unc.casefold()
                assert (Path(letter+chr(92))/name/'backup'/'backup.txt').read_bytes()==b'backup fixture'
                print('PASS live map and read temporary drive',flush=True)
            finally:
                if mapped_target(letter).casefold()==unc.casefold():
                    disconnect_drive(letter,unc)
                    print('Temporary drive removed',flush=True)
        success=True
    finally:
        cleanup_error=None
        if created_root:
            try:
                if not success:
                    print('PRESERVED NAS fixture after live audit failure: '+str(root),flush=True)
                elif not root_is_owned():
                    cleanup_error=RuntimeError('NAS fixture cleanup guard failed; preserving the directory.')
                    print('PRESERVED NAS fixture: resolved path did not pass ownership guard',flush=True)
                else:
                    if root.exists():shutil.rmtree(root)
                    if root.exists():raise RuntimeError('Owned NAS fixture directory remains after cleanup.')
                    print('Owned NAS fixture directory removed',flush=True)
            except Exception as error:
                cleanup_error=error
                print('PRESERVED NAS fixture after cleanup error: '+type(error).__name__,flush=True)
        try:
            client.disconnect()
        finally:
            if cleanup_error:
                raise cleanup_error
        if created_root:
            assert not root.exists()
        print('Owned local temporary directory and NAS fixture cleanup completed',flush=True)

if __name__=='__main__':
    import sys
    if len(sys.argv)==4 and sys.argv[1]=='--live':
        live_buttons(sys.argv[2],sys.argv[3])
    else:
        unittest.main()

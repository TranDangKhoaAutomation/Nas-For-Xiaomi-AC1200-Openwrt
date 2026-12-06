import unittest
from pathlib import Path
from unittest.mock import patch
from safe_backup import backup_args, overloaded, NasHealth
class BackupTests(unittest.TestCase):
    def test_flags_and_limits(self):
        a=backup_args(r'F:\\Data',r'\\\\100.114.53.95\dangkhoa\HDD',4,Path('log.txt'))
        self.assertIn('/MT:4',a)
        for f in ('/Z','/XC','/XN','/XO','/XJ'):
            self.assertIn(f,a)
        for f in ('/MIR','/PURGE','/MOVE','/MOV'):
            self.assertNotIn(f,a)
        with self.assertRaises(ValueError):
            backup_args(r'F:\\Data',r'\\\\100.114.53.95\dangkhoa\HDD',8,'log')
    def test_overload(self):
        self.assertFalse(overloaded(2.15,49))
        self.assertTrue(overloaded(4,50))
        self.assertTrue(overloaded(1,14))
    def test_no_public_rpc(self):
        with self.assertRaises(ValueError):
            NasHealth('8.8.8.8','root','unused')
    def test_metrics(self):
        h=object.__new__(NasHealth)
        with patch.object(h,'call',return_value={'load':[131072,0,0],'memory':{'available':120,'total':240}}):
            self.assertEqual(h.sample(),(2,50))
if __name__=='__main__':
    unittest.main()

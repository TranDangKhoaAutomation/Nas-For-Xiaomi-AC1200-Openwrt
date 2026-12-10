import unittest
from open_nas import parse_link


class LinkValidation(unittest.TestCase):
    def test_valid_share_roots(self):
        self.assertEqual(parse_link('mynas://open?host=100.114.53.95&share=BITLOCKER'),
                         ('100.114.53.95', r'\\100.114.53.95\BITLOCKER'))
        self.assertEqual(parse_link('mynas://open?host=192.168.1.1&share=My%20Data')[1],
                         r'\\192.168.1.1\My Data')

    def test_mynas_alias_has_same_validated_ip(self):
        from open_nas import valid_host, display_host, NAS_ALIAS_IP
        for alias in ('mynas', 'MYNAS', NAS_ALIAS_IP):
            self.assertEqual(valid_host(alias), NAS_ALIAS_IP)
        self.assertEqual(display_host(NAS_ALIAS_IP), 'mynas')
        self.assertEqual(display_host('192.168.1.1'), '192.168.1.1')
        self.assertEqual(parse_link('mynas://open?host=mynas&share=DANGKHOA'),
                         (NAS_ALIAS_IP, r'\\100.114.53.95\DANGKHOA'))

    def test_refuses_public_hosts_and_non_share_payloads(self):
        for link in (
            'mynas://open?host=8.8.8.8&share=data',
            'mynas://open?host=evil.example&share=data',
            'mynas://open?host=192.168.1.1&share=data%5Cfile.exe',
            'mynas://open?host=192.168.1.1&share=..',
            'mynas://open?host=192.168.1.1&share=data%22%20%26%20calc',
            'mynas://open?host=192.168.1.1&share=data&command=calc',
            'mynas://open?host=192.168.1.1&host=10.0.0.1&share=data',
            'mynas://open/run?host=192.168.1.1&share=data',
            'file://192.168.1.1/data',
            'mynas://open?host=192.168.1.1&share=data%00',
        ):
            with self.subTest(link=link), self.assertRaises(ValueError):
                parse_link(link)


if __name__ == '__main__':
    unittest.main()

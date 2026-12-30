import sys
import os
import distutils.errors
import platform
import urllib.request
import urllib.parse
import urllib.error
import http.client

import pytest

import setuptools.package_index
from .textwrap import DALS


class TestPackageIndex:
    def test_regex(self):
        hash_url = 'http://other_url?:action=show_md5&amp;'
        hash_url += 'digest=0123456789abcdef0123456789abcdef'
        doc = """
            <a href="http://some_url">Name</a>
            (<a title="MD5 hash"
            href="{hash_url}">md5</a>)
        """.lstrip().format(**locals())
        assert setuptools.package_index.PYPI_MD5.match(doc)

    def test_bad_url_bad_port(self):
        index = setuptools.package_index.PackageIndex()
        url = 'http://127.0.0.1:0/nonesuch/test_package_index'
        try:
            v = index.open_url(url)
        except Exception as v:
            assert url in str(v)
        else:
            assert isinstance(v, urllib.error.HTTPError)

    def test_bad_url_typo(self):
        # issue 16
        # easy_install inquant.contentmirror.plone breaks because of a typo
        # in its home URL
        index = setuptools.package_index.PackageIndex(
            hosts=('www.example.com',)
        )

        url = (
            'url:%20https://svn.plone.org/svn'
            '/collective/inquant.contentmirror.plone/trunk'
        )
        try:
            v = index.open_url(url)
        except Exception as v:
            assert url in str(v)
        else:
            assert isinstance(v, urllib.error.HTTPError)

    def test_bad_url_bad_status_line(self):
        index = setuptools.package_index.PackageIndex(
            hosts=('www.example.com',)
        )

        def _urlopen(*args):
            raise http.client.BadStatusLine('line')

        index.opener = _urlopen
        url = 'http://example.com'
        try:
            index.open_url(url)
        except Exception as exc:
            assert 'line' in str(exc)
        else:
            raise AssertionError('Should have raise here!')

    def test_bad_url_double_scheme(self):
        """
        A bad URL with a double scheme should raise a DistutilsError.
        """
        index = setuptools.package_index.PackageIndex(
            hosts=('www.example.com',)
        )

        # issue 20
        url = 'http://http://svn.pythonpaste.org/Paste/wphp/trunk'
        try:
            index.open_url(url)
        except distutils.errors.DistutilsError as error:
            msg = str(error)
            assert (
                'nonnumeric port' in msg
                or 'getaddrinfo failed' in msg
                or 'Name or service not known' in msg
            )
            return
        raise RuntimeError("Did not raise")

    def test_bad_url_screwy_href(self):
        index = setuptools.package_index.PackageIndex(
            hosts=('www.example.com',)
        )

        # issue #160
        if sys.version_info[0] == 2 and sys.version_info[1] == 7:
            # this should not fail
            url = 'http://example.com'
            page = ('<a href="http://www.famfamfam.com]('
                    'http://www.famfamfam.com/">')
            index.process_index(url, page)

    def test_url_ok(self):
        index = setuptools.package_index.PackageIndex(
            hosts=('www.example.com',)
        )
        url = 'file:///tmp/test_package_index'
        assert index.url_ok(url, True)

    def test_parse_bdist_wininst(self):
        parse = setuptools.package_index.parse_bdist_wininst

        actual = parse('reportlab-2.5.win32-py2.4.exe')
        expected = 'reportlab-2.5', '2.4', 'win32'
        assert actual == expected

        actual = parse('reportlab-2.5.win32.exe')
        expected = 'reportlab-2.5', None, 'win32'
        assert actual == expected

        actual = parse('reportlab-2.5.win-amd64-py2.7.exe')
        expected = 'reportlab-2.5', '2.7', 'win-amd64'
        assert actual == expected

        actual = parse('reportlab-2.5.win-amd64.exe')
        expected = 'reportlab-2.5', None, 'win-amd64'
        assert actual == expected

    def test__vcs_split_rev_from_url(self):
        """
        Test the basic usage of _vcs_split_rev_from_url
        """
        vsrfu = setuptools.package_index.PackageIndex._vcs_split_rev_from_url
        url, rev = vsrfu('https://example.com/bar@2995')
        assert url == 'https://example.com/bar'
        assert rev == '2995'

    def test_local_index(self, tmpdir):
        """
        local_open should be able to read an index from the file system.
        """
        index_file = tmpdir / 'index.html'
        with index_file.open('w') as f:
            f.write('<div>content</div>')
        url = 'file:' + urllib.request.pathname2url(str(tmpdir)) + '/'
        res = setuptools.package_index.local_open(url)
        assert 'content' in res.read()

    def test_egg_fragment(self):
        """
        EGG fragments must comply to PEP 440
        """
        epoch = [
            '',
            '1!',
        ]
        releases = [
            '0',
            '0.0',
            '0.0.0',
        ]
        pre = [
            'a0',
            'b0',
            'rc0',
        ]
        post = [
            '.post0'
        ]
        dev = [
            '.dev0',
        ]
        local = [
            ('', ''),
            ('+ubuntu.0', '+ubuntu.0'),
            ('+ubuntu-0', '+ubuntu.0'),
            ('+ubuntu_0', '+ubuntu.0'),
        ]
        versions = [
            [''.join([e, r, p, loc]) for loc in locs]
            for e in epoch
            for r in releases
            for p in sum([pre, post, dev], [''])
            for locs in local]
        for v, vc in versions:
            dists = list(setuptools.package_index.distros_for_url(
                'http://example.com/example.zip#egg=example-' + v))
            assert dists[0].version == ''
            assert dists[1].version == vc

    def test_download_git_with_rev(self, tmp_path, fake_process):
        url = 'git+https://github.example/group/project@master#egg=foo'
        index = setuptools.package_index.PackageIndex()

        expected_dir = tmp_path / 'project@master'
        fake_process.register_subprocess([
            'git',
            'clone',
            '--quiet',
            'https://github.example/group/project',
            str(expected_dir),
        ])
        fake_process.register_subprocess(['git', '-C', str(expected_dir), 'checkout', '--quiet', 'master'])

        result = index.download(url, tmp_path)

        assert result == str(expected_dir)
        assert len(fake_process.calls) == 2

    def test_download_git_no_rev(self, tmp_path, fake_process):
        url = 'git+https://github.example/group/project#egg=foo'
        index = setuptools.package_index.PackageIndex()

        expected_dir = tmp_path / 'project'
        fake_process.register_subprocess([
            'git',
            'clone',
            '--quiet',
            'https://github.example/group/project',
            str(expected_dir),
        ])
        index.download(url, tmp_path)

    def test_download_svn(self, tmp_path, fake_process):
        url = 'svn+https://svn.example/project#egg=foo'
        index = setuptools.package_index.PackageIndex()
        expected_dir = tmp_path / 'project'
        fake_process.register_subprocess([
            'svn',
            'checkout',
            '-q',
            'svn+https://svn.example/project',
            str(expected_dir),
        ])
        with pytest.warns(UserWarning):
            index.download(url, tmp_path)

    @staticmethod
    def _forbid_shell(monkeypatch):
        """
        VCS downloads must never hand a URL-derived command line to a shell.
        """
        def system(command):
            raise AssertionError("shell invoked: %r" % (command,))
        monkeypatch.setattr(os, 'system', system)

    def test_download_git_shell_injection(self, tmp_path, fake_process,
                                          monkeypatch):
        """
        Shell metacharacters in a git URL and revision are passed to git
        verbatim as single arguments (CVE-2024-6345).
        """
        self._forbid_shell(monkeypatch)
        url = (
            'git+https://github.example/group/project&&touch pwned'
            '@master&&touch pwned#egg=foo'
        )
        index = setuptools.package_index.PackageIndex()

        expected_dir = tmp_path / 'project&&touch pwned@master&&touch pwned'
        fake_process.register_subprocess([
            'git',
            'clone',
            '--quiet',
            'https://github.example/group/project&&touch pwned',
            str(expected_dir),
        ])
        fake_process.register_subprocess([
            'git',
            '-C',
            str(expected_dir),
            'checkout',
            '--quiet',
            'master&&touch pwned',
        ])

        result = index.download(url, tmp_path)

        assert result == str(expected_dir)
        assert len(fake_process.calls) == 2

    def test_download_hg_shell_injection(self, tmp_path, fake_process,
                                         monkeypatch):
        """
        Shell metacharacters in an hg URL and revision are passed to hg
        verbatim as single arguments (CVE-2024-6345).
        """
        self._forbid_shell(monkeypatch)
        url = 'hg+https://hg.example/project`touch pwned`@tip&&touch pwned'
        index = setuptools.package_index.PackageIndex()

        expected_dir = tmp_path / 'project`touch pwned`@tip&&touch pwned'
        fake_process.register_subprocess([
            'hg',
            'clone',
            '--quiet',
            'https://hg.example/project`touch pwned`',
            str(expected_dir),
        ])
        fake_process.register_subprocess([
            'hg',
            '--cwd',
            str(expected_dir),
            'up',
            '-C',
            '-r',
            'tip&&touch pwned',
            '-q',
        ])

        result = index.download(url, tmp_path)

        assert result == str(expected_dir)
        assert len(fake_process.calls) == 2

    def test_download_svn_shell_injection(self, tmp_path, fake_process,
                                          monkeypatch):
        """
        Shell metacharacters in an svn URL are passed to svn verbatim as
        a single argument (CVE-2024-6345).
        """
        self._forbid_shell(monkeypatch)
        url = 'svn+https://svn.example/project$(touch pwned)#egg=foo'
        index = setuptools.package_index.PackageIndex()

        expected_dir = tmp_path / 'project$(touch pwned)'
        fake_process.register_subprocess([
            'svn',
            'checkout',
            '-q',
            'svn+https://svn.example/project$(touch pwned)',
            str(expected_dir),
        ])
        with pytest.warns(UserWarning):
            result = index.download(url, tmp_path)

        assert result == str(expected_dir)
        assert len(fake_process.calls) == 1

    # CVE-2025-47273: the download filename is derived from the URL, and
    # ``os.path.join`` discards ``tmpdir`` outright whenever that name is
    # absolute or carries a Windows drive letter.  Every path separator,
    # drive letter and leading parent reference must therefore be sanitized
    # away, confining the download to a single entry inside ``tmpdir``.
    @pytest.mark.parametrize(
        'name,expected',
        [
            # absolute POSIX path (the reported attack)
            (
                '/home/user/.ssh/authorized_keys',
                '_home_user_.ssh_authorized_keys',
            ),
            # Windows drive letters, absolute and drive-relative
            ('C:\\Windows\\Temp\\evil', 'C__Windows_Temp_evil'),
            ('D:evil', 'D_evil'),
            ('D:../evil', 'D___evil'),
            # parent directory references
            ('..', '_'),
            ('../../etc/cron.d/evil', '____etc_cron.d_evil'),
            ('..\\..\\evil', '____evil'),
            # a relative subdirectory is not an escape, but is still not a
            # location the caller asked to write to
            ('subdir/evil', 'subdir_evil'),
            # ordinary names are untouched
            ('setuptools-58.1.0.tar.gz', 'setuptools-58.1.0.tar.gz'),
            ('foo..bar', 'foo..bar'),
        ],
    )
    def test_resolve_download_filename(self, tmpdir, name, expected):
        url = 'https://anyhost/' + urllib.parse.quote(name, safe='')
        index = setuptools.package_index.PackageIndex()

        filename = index._resolve_download_filename(url, str(tmpdir))

        assert filename == os.path.join(str(tmpdir), expected)
        # the resolved name is a direct child of the download directory
        assert os.path.dirname(filename) == str(tmpdir)

    def test_resolve_download_filename_no_path(self, tmpdir):
        index = setuptools.package_index.PackageIndex()

        filename = index._resolve_download_filename(
            'https://anyhost/', str(tmpdir))

        assert filename == os.path.join(str(tmpdir), '__downloaded__')

    def test_resolve_download_filename_egg_zip(self, tmpdir):
        index = setuptools.package_index.PackageIndex()

        filename = index._resolve_download_filename(
            'https://anyhost/foo-1.0-py3.6.egg.zip', str(tmpdir))

        assert filename == os.path.join(str(tmpdir), 'foo-1.0-py3.6.egg')

    def test_resolve_download_filename_outside_tmpdir(self, tmp_path,
                                                      monkeypatch):
        """
        Should a name ever survive sanitizing as an absolute path, the
        resolved filename is rejected rather than written outside
        ``tmpdir`` (CVE-2025-47273).
        """
        cls = setuptools.package_index.PackageIndex
        monkeypatch.setattr(cls, '_sanitize', staticmethod(lambda name: name))
        download_dir = tmp_path / 'downloads'
        # an absolute path on every platform, outside the download dir
        target = str(tmp_path / 'outside' / 'pwned')
        url = 'https://anyhost/' + urllib.parse.quote(target, safe='')

        with pytest.raises(ValueError, match='Invalid filename'):
            cls._resolve_download_filename(url, download_dir)

    def test_download_bad_filename(self, tmp_path, monkeypatch):
        """
        A URL naming an absolute path must be downloaded inside the
        requested directory, never at the attacker-chosen location
        (CVE-2025-47273).
        """
        download_dir = tmp_path / 'downloads'
        download_dir.mkdir()
        outside = tmp_path / 'outside'
        outside.mkdir()
        # an absolute path on every platform, so the unpatched
        # os.path.join(tmpdir, name) would discard tmpdir entirely
        target = str(outside / 'pwned')
        url = 'https://anyhost/' + urllib.parse.quote(target, safe='')

        index = setuptools.package_index.PackageIndex()
        written = []

        def _download_to(self, url, filename):
            written.append(filename)
            with open(filename, 'wb') as fp:
                fp.write(b'payload')
            return {}

        cls = setuptools.package_index.PackageIndex
        monkeypatch.setattr(cls, '_download_to', _download_to)

        result = index.download(url, str(download_dir))

        assert not os.path.exists(target), "wrote outside the download dir"
        assert written == [result]
        assert os.path.dirname(result) == str(download_dir)
        assert os.path.exists(result)


class TestContentCheckers:
    def test_md5(self):
        checker = setuptools.package_index.HashChecker.from_url(
            'http://foo/bar#md5=f12895fdffbd45007040d2e44df98478')
        checker.feed('You should probably not be using MD5'.encode('ascii'))
        assert checker.hash.hexdigest() == 'f12895fdffbd45007040d2e44df98478'
        assert checker.is_valid()

    def test_other_fragment(self):
        "Content checks should succeed silently if no hash is present"
        checker = setuptools.package_index.HashChecker.from_url(
            'http://foo/bar#something%20completely%20different')
        checker.feed('anything'.encode('ascii'))
        assert checker.is_valid()

    def test_blank_md5(self):
        "Content checks should succeed if a hash is empty"
        checker = setuptools.package_index.HashChecker.from_url(
            'http://foo/bar#md5=')
        checker.feed('anything'.encode('ascii'))
        assert checker.is_valid()

    def test_get_hash_name_md5(self):
        checker = setuptools.package_index.HashChecker.from_url(
            'http://foo/bar#md5=f12895fdffbd45007040d2e44df98478')
        assert checker.hash_name == 'md5'

    def test_report(self):
        checker = setuptools.package_index.HashChecker.from_url(
            'http://foo/bar#md5=f12895fdffbd45007040d2e44df98478')
        rep = checker.report(lambda x: x, 'My message about %s')
        assert rep == 'My message about md5'


@pytest.fixture
def temp_home(tmpdir, monkeypatch):
    key = (
        'USERPROFILE'
        if platform.system() == 'Windows' and sys.version_info > (3, 8) else
        'HOME'
    )

    monkeypatch.setitem(os.environ, key, str(tmpdir))
    return tmpdir


class TestPyPIConfig:
    def test_percent_in_password(self, temp_home):
        pypirc = temp_home / '.pypirc'
        pypirc.write(DALS("""
            [pypi]
            repository=https://pypi.org
            username=jaraco
            password=pity%
        """))
        cfg = setuptools.package_index.PyPIConfig()
        cred = cfg.creds_by_repository['https://pypi.org']
        assert cred.username == 'jaraco'
        assert cred.password == 'pity%'


@pytest.mark.timeout(1)
def test_REL_DoS():
    """
    REL should not hang on a contrived attack string.
    """
    setuptools.package_index.REL.search('< rel=' + ' ' * 2**12)

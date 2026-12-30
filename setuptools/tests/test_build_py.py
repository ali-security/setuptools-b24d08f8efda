import os
import stat
import shutil
import unicodedata
from pathlib import Path

import pytest

from setuptools.dist import Distribution


def test_directories_in_package_data_glob(tmpdir_cwd):
    """
    Directories matching the glob in package_data should
    not be included in the package data.

    Regression test for #261.
    """
    dist = Distribution(dict(
        script_name='setup.py',
        script_args=['build_py'],
        packages=[''],
        name='foo',
        package_data={'': ['path/*']},
    ))
    os.makedirs('path/subpath')
    dist.parse_command_line()
    dist.run_commands()


def test_exclude_package_data_unicode_normalization(tmpdir_cwd):
    """
    An ``exclude-package-data`` pattern authored NFC must drop a data file
    whose on-disk name is NFD: on macOS APFS/HFS+ the two name the same file,
    and even on a normalization-exact filesystem the decomposed name can be
    committed and reach the build. Otherwise the file is published in the
    wheel despite the exclusion.

    Regression test for GHSA-h35f-9h28-mq5c.
    """
    nfc_name = unicodedata.normalize('NFC', 'café.txt')
    nfd_name = unicodedata.normalize('NFD', 'café.txt')
    assert nfc_name != nfd_name  # the two byte forms genuinely differ
    # the data file lands on disk under its decomposed (NFD) name ...
    os.makedirs('foo')
    Path('foo', '__init__.py').touch()
    Path('foo', nfd_name).write_text('secret', encoding='utf-8')
    Path('foo', 'keep.txt').write_text('data', encoding='utf-8')
    dist = Distribution(dict(
        script_name='setup.py',
        script_args=['build_py'],
        name='foo',
        packages=['foo'],
        include_package_data=False,
        package_data={'': ['*.txt']},
        # ... and is excluded by the composed (NFC) form.
        exclude_package_data={'': [nfc_name]},
    ))
    dist.parse_command_line()
    dist.run_commands()

    built = {
        unicodedata.normalize('NFC', p.name)
        for p in Path('build', 'lib', 'foo').iterdir()
    }
    assert 'keep.txt' in built
    assert nfc_name not in built, "excluded file leaked into the build"


def test_read_only(tmpdir_cwd):
    """
    Ensure read-only flag is not preserved in copy
    for package modules and package data, as that
    causes problems with deleting read-only files on
    Windows.

    #1451
    """
    dist = Distribution(dict(
        script_name='setup.py',
        script_args=['build_py'],
        packages=['pkg'],
        package_data={'pkg': ['data.dat']},
        name='pkg',
    ))
    os.makedirs('pkg')
    open('pkg/__init__.py', 'w').close()
    open('pkg/data.dat', 'w').close()
    os.chmod('pkg/__init__.py', stat.S_IREAD)
    os.chmod('pkg/data.dat', stat.S_IREAD)
    dist.parse_command_line()
    dist.run_commands()
    shutil.rmtree('build')


@pytest.mark.xfail(
    'platform.system() == "Windows"',
    reason="On Windows, files do not have executable bits",
    raises=AssertionError,
    strict=True,
)
def test_executable_data(tmpdir_cwd):
    """
    Ensure executable bit is preserved in copy for
    package data, as users rely on it for scripts.

    #2041
    """
    dist = Distribution(dict(
        script_name='setup.py',
        script_args=['build_py'],
        packages=['pkg'],
        package_data={'pkg': ['run-me']},
        name='pkg',
    ))
    os.makedirs('pkg')
    open('pkg/__init__.py', 'w').close()
    open('pkg/run-me', 'w').close()
    os.chmod('pkg/run-me', 0o700)

    dist.parse_command_line()
    dist.run_commands()

    assert os.stat('build/lib/pkg/run-me').st_mode & stat.S_IEXEC, \
        "Script is not executable"

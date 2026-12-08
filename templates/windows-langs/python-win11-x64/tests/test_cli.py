from winapp.cli import main

def test_version(capsys):
    assert main(["--version"]) == 0
    assert "win-x64" in capsys.readouterr().out

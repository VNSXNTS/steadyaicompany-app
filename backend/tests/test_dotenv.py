import os

from app.core.dotenv import _parse_line, load_env_files


def test_parse_basic_and_quotes():
    assert _parse_line("A=1") == ("A", "1")
    assert _parse_line('B="x y"') == ("B", "x y")
    assert _parse_line("export C='z'") == ("C", "z")
    assert _parse_line("D=val # nota") == ("D", "val")
    assert _parse_line("# comentario") is None
    assert _parse_line("sem igual") is None
    assert _parse_line("A B=1") is None


def test_loads_without_overriding_and_skips_empty(tmp_path, monkeypatch):
    monkeypatch.delenv("STEADY_SKIP_DOTENV", raising=False)
    monkeypatch.setenv("T_JA_DEFINIDA", "do-shell")
    monkeypatch.delenv("T_NOVA", raising=False)
    monkeypatch.delenv("T_VAZIA", raising=False)
    f = tmp_path / ".env"
    f.write_text("T_JA_DEFINIDA=do-arquivo\nT_NOVA=ok\nT_VAZIA=\n", encoding="utf-8")
    loaded = load_env_files([f])
    assert loaded == ["T_NOVA"]
    assert os.environ["T_JA_DEFINIDA"] == "do-shell"
    assert os.environ["T_NOVA"] == "ok"
    assert "T_VAZIA" not in os.environ
    monkeypatch.delenv("T_NOVA")


def test_first_file_wins_and_missing_file_ok(tmp_path, monkeypatch):
    monkeypatch.delenv("STEADY_SKIP_DOTENV", raising=False)
    monkeypatch.delenv("T_X", raising=False)
    a, b = tmp_path / "a.env", tmp_path / "b.env"
    a.write_text("T_X=primeiro\n")
    b.write_text("T_X=segundo\n")
    load_env_files([tmp_path / "nao-existe", a, b])
    assert os.environ["T_X"] == "primeiro"
    monkeypatch.delenv("T_X")


def test_skip_flag_disables(tmp_path, monkeypatch):
    monkeypatch.setenv("STEADY_SKIP_DOTENV", "1")
    monkeypatch.delenv("T_Y", raising=False)
    f = tmp_path / ".env"
    f.write_text("T_Y=1\n")
    assert load_env_files([f]) == []
    assert "T_Y" not in os.environ


def test_values_never_returned_or_logged(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("STEADY_SKIP_DOTENV", raising=False)
    monkeypatch.delenv("T_SEGREDO", raising=False)
    f = tmp_path / ".env"
    f.write_text("T_SEGREDO=valor-muito-secreto\n")
    loaded = load_env_files([f])
    out = capsys.readouterr()
    assert "valor-muito-secreto" not in str(loaded) + out.out + out.err
    monkeypatch.delenv("T_SEGREDO")

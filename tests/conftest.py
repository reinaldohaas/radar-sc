import pytest

from mcp_radar import sintetico as S


@pytest.fixture
def cenario(tmp_path):
    """Grava um cenário sintético e devolve o caminho do evento.toml."""
    def criar(z, v, centro=(0.0, 0.0), raio=10.0, **k):
        S.gravar_cenario(tmp_path / "vol", z, v, **k)
        return S.arquivo_evento(tmp_path, centro, raio)
    return criar

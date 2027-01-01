"""Matriz de hipóteses, GOES sem rede e o servidor MCP visto por um cliente."""
import asyncio
from datetime import datetime

import numpy as np
import pytest

from mcp_radar import goes
from mcp_radar import matriz as MAT
from mcp_radar import sintetico as S

N = "0"


def asp(T=N, S=N, L=N, G=N, **k):
    return dict(aspecto="a", fonte="f", T=T, S=S, L=L, G=G, **k)


def test_relato_e_taxa_de_base_ficam_fora():
    r = MAT.contar([asp("+F", tipo="relato"), asp("+F", tipo="taxa_base"), asp(L="+f")])
    assert r["contados"] == 1 and r["resumo"]["T"]["a_favor"] == 0


def test_aspecto_que_nao_distingue_vira_neutro():
    r = MAT.contar([asp("+F", "+F", "+F", "+F")])
    assert all(v["a_favor"] == 0 for v in r["resumo"].values())


def test_so_descarta_supercelula():
    r = MAT.contar([asp("-F", "-F", "+F", "+F", so_descarta_supercelula="sim")])
    assert r["resumo"]["T"]["contra"] == 1 and r["resumo"]["S"]["contra"] == 0 and r["resumo"]["L"]["a_favor"] == 0


def test_gustnado_nao_passa_a_frente_do_vento_em_linha_reta():
    r = MAT.contar([asp(G="+F"), asp(L="-F", G="+F")])
    assert r["ordem_heuer"].index("L") < r["ordem_heuer"].index("G")


def test_marca_invalida_e_recusada():
    with pytest.raises(ValueError, match="marca inválida"):
        MAT.contar([asp("++")])


def test_salto_de_raios_usa_as_cinco_variacoes_imediatamente_anteriores():
    """Regressão: uma variação grande logo antes entra no sigma e impede o falso salto."""
    minutos = np.arange(-12, 21)
    assert goes.salto_de_raios(minutos, np.full(33, 12.0)) == []
    variacoes = [0, 1, -1, 1, -1, 1, -1, 1, 0, 20, 12, 0, 0, 0, 0, 0]
    m2 = 12 + np.r_[0, np.cumsum(variacoes)]              # taxa média de 2 min, com a subida de 20 e depois a de 12
    taxa = np.repeat(m2, 2).astype(float)[1:]
    assert goes.salto_de_raios(minutos, taxa) == [8]


class _FsComFalha:
    def ls(self, caminho):
        return [caminho + "/OR_GLM-L2-LCFA_G19_s20260011200000_e_c.nc"]

    def cat(self, u):
        raise OSError("rede")


def test_falha_de_download_do_glm_nao_vira_zero_raios(tmp_path, monkeypatch):
    """Regressão: arquivo não lido é ausência de medida, não ausência de raios."""
    pytest.importorskip("h5py")
    monkeypatch.setattr(goes, "_fs", lambda: _FsComFalha())
    with pytest.raises(OSError, match="não lidos"):
        goes.raios(datetime(2026, 1, 1, 12), datetime(2026, 1, 1, 12, 5), -27, -52, 30, tmp_path)
    assert not list(tmp_path.glob("*.npy"))


def test_cliente_mcp_ve_as_12_ferramentas_e_chama_uma(cenario):
    from mcp.client import Client

    from mcp_radar.servidor import servidor
    ev = cenario(S.chuva_com_celula(20, 10, u=0), S.vento_com_vortice(10, 0), n_volumes=1)

    async def usar():
        async with Client(servidor) as c:
            nomes = {t.name for t in (await c.list_tools()).tools}
            r = await c.call_tool("volumes_disponiveis", {"evento": ev})
            erro = await c.call_tool("refletividade_e_topos", {"evento": ev, "hora_utc": "18:00"})
            p = await c.get_prompt("diagnostico_tempestade", {"evento": ev})
            return nomes, r, erro, p
    nomes, r, erro, p = asyncio.run(usar())
    assert len(nomes) == 12
    assert not r.is_error
    assert erro.is_error                                  # hora sem volume: erro explícito, não resposta vazia
    assert "matriz_hipoteses" in p.messages[0].content.text

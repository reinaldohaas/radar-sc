"""Testes diretos do cisalhamento, da dobra e do teste da emenda."""
import numpy as np
import pytest

from mcp_radar.radar import modo as M
from mcp_radar.radar import velocidade as V
from mcp_radar.radar.leitor import Fatia
from mcp_radar import sintetico as S


@pytest.mark.parametrize("nr", [360, 720])
def test_cisalhamento_de_rankine_nao_depende_do_passo_em_azimute(nr):
    """Regressão: no interior de um vórtice de Rankine o cisalhamento azimutal é vmax/raio (rotação sólida)."""
    x, y, _ = S.geometria(0.5, nr=nr)
    U = V.vortice_rankine(x, y, 0.0, 30.0, 30.0, 3.0)
    r = (np.arange(U.shape[1]) + 0.5) * 0.5
    C = V.cisalhamento(U, r, 1.0, passo_az=360 / nr)
    assert C[0, 59] == pytest.approx(30.0 / 3000.0, rel=0.1)


def test_campos_usam_o_passo_em_azimute_do_volume():
    x, y, _ = S.geometria(0.5, nr=720)
    f = Fatia(0.5, np.arange(720) * 0.5, (np.arange(160) + 0.5) * 0.5, S.velocidade_radial(x, y, 10, 0), None, 31.25)
    assert V.campos_volume([f], None, rmax=40)[0]["passo_az"] == pytest.approx(0.5)


def test_dobra_e_correcao():
    assert V.dobra(40.0, 31.25) == pytest.approx(-22.5)
    x, y, _ = S.geometria(0.5)
    real = S.velocidade_radial(x, y, 40, 0)
    f = Fatia(0.5, np.arange(360.0), (np.arange(160) + 0.5) * 0.5, V.dobra(real, 31.25), None, 31.25)
    U, *_ = V.desdobrar(f, V.vad(f), 60)
    assert np.nanpercentile(np.abs(U - real[:, :U.shape[1]]), 99) < 1.0


def _campo_com_emenda(largura_mascara):
    """Vórtice com os gates do máximo marcados como emenda, numa vizinhança de largura dada."""
    x, y, h = S.geometria(0.5)
    U = V.vortice_rankine(x, y, 0.0, 30.0, 45.0, 1.5)
    e = np.hypot(x, y - 30.0) < largura_mascara
    r = (np.arange(U.shape[1]) + 0.5) * 0.5
    return {"U": U, "x": x, "y": y, "h": h, "r": r, "Z": np.full(U.shape, 50.0), "emendas": e, "ele": 0.5, "passo_az": 1.0}


def test_emenda_que_apaga_a_vizinhanca_e_inconclusiva():
    """Regressão: se o teste retira mais da metade dos gates a 1 km do máximo, não prova nem descarta rotação."""
    gs = M.giros_elevacao(_campo_com_emenda(4.0))
    assert gs and all(g["emenda_inconclusiva"] and not g["emenda"] for g in gs)
    cols, descartados = M.colunas([gs])
    assert cols == [] and descartados == 0


def test_vortice_longe_de_emenda_e_mantido():
    gs = M.giros_elevacao(_campo_com_emenda(0.0))
    assert gs and not any(g["emenda"] or g["emenda_inconclusiva"] for g in gs)


def test_z_e_emparelhado_pela_elevacao():
    """Regressão: se dBZ tem uma elevação a mais, Z não pode ser lido de outra altura."""
    def f(ele, valor):
        return Fatia(ele, np.arange(360.0), (np.arange(160) + 0.5) * 0.5, np.full((360, 160), float(valor)), None, 31.25)
    c = V.campos_volume([f(0.9, 5), f(1.8, 5)], [f(0.5, 10), f(0.9, 20), f(1.8, 30)], rmax=40, ele_vad=0)
    assert [q["Z"][0, 0] for q in c] == [20, 30]

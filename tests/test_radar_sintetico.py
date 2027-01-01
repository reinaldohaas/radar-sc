"""Cada teste grava volumes sintéticos com resposta conhecida e confere o que a ferramenta devolve."""
import numpy as np
import pytest

from mcp_radar import ferramentas as F
from mcp_radar import sintetico as S

A = dict(alcance_km=70.0)
LEVE = dict(nb=70, passo_r=1.0, elevacoes=(0.5, 1.3, 2.4, 4.0, 6.4, 10.0, 19.5))      # menos gates: testes de velocidade rápidos


def test_leitor_recupera_campo_e_geometria(cenario, tmp_path):
    ev = cenario(S.chuva_com_celula(20, 10, u=0), S.vento_com_vortice(10, 0), n_volumes=1)
    r = F.volumes_disponiveis(ev)
    assert r["n_volumes"] == 1 and r["variaveis"] == ["V", "dBZ"]
    z = F.refletividade_e_topos(ev, "12:00", x_km=20, y_km=10, raio_km=8, **A)
    assert z["zmax_dbz"] == pytest.approx(58, abs=0.5)
    assert np.hypot(z["posicao_zmax_km"][0] - 20, z["posicao_zmax_km"][1] - 10) <= 1.5


def test_topo_perto_do_radar_e_marcado_subestimado(cenario):
    ev = cenario(S.chuva_com_celula(8, 0, u=0), S.vento_com_vortice(10, 0), n_volumes=1)
    assert "TOPO SUBESTIMADO" in F.refletividade_e_topos(ev, "12:00", x_km=8, y_km=0, raio_km=3, **A)["testes"]["cone_de_silencio"]
    longe = F.refletividade_e_topos(ev, "12:00", x_km=50, y_km=0, raio_km=3, **A)
    assert "SUBESTIMADO" not in longe["testes"]["cone_de_silencio"]


def test_vento_uniforme_dobrado_nao_gera_rotacao(cenario):
    ev = cenario(S.chuva_com_celula(-30, 0), S.vento_com_vortice(40, 0), **LEVE)          # 40 m/s > Nyquist (31,25)
    r = F.cisalhamento_azimutal(ev, "12:12", x_km=-25, y_km=5, raio_km=15, **A)
    assert not r["camada_0_2_km"]["acima_do_limiar_apos_teste"]
    c = F.colunas_de_giro(ev, "12:12", x_km=-25, y_km=5, raio_km=15, **A)
    assert c["colunas"] == []


def test_vortice_profundo_e_persistente(cenario):
    z = S.chuva_com_celula(-34, 20, fundo=20)
    v = S.vento_com_vortice(2, 0, vmax=50, raio_km=1.5, x0=-34, y0=20)
    ev = cenario(z, v, vn=60.0, **LEVE)
    c = F.colunas_de_giro(ev, "12:12", x_km=-19.6, y_km=20, raio_km=8, **A)
    boas = [q for q in c["colunas"] if q["persistente"] and q["n_elev"] >= 3]
    assert boas, c["colunas"]
    assert min(np.hypot(q["x"] + 19.6, q["y"] - 20) for q in boas) < 2.0


def test_vortice_em_um_so_volume_nao_e_persistente(cenario):
    z = S.chuva_com_celula(-34, 20, fundo=20)
    v = S.vento_com_vortice(2, 0, vmax=50, raio_km=1.5, x0=-34, y0=20, hmax=0.8, so_no_minuto=12)
    c = F.colunas_de_giro(cenario(z, v, vn=60.0, **LEVE), "12:12", x_km=-19.6, y_km=20, raio_km=8, **A)
    assert c["colunas"] and not any(q["persistente"] for q in c["colunas"])


def test_mesociclone_largo_fica_abaixo_do_limiar_das_colunas(cenario):
    """Limite de detecção documentado: 20 m/s com raio de 2,5 km dá 8e-3 s-1, abaixo do limiar de 20e-3 s-1."""
    z = S.chuva_com_celula(-34, 20, fundo=20)
    v = S.vento_com_vortice(2, 0, vmax=20, raio_km=2.5, x0=-34, y0=20)
    ev = cenario(z, v, **LEVE)
    assert F.colunas_de_giro(ev, "12:12", x_km=-19.6, y_km=20, raio_km=8, **A)["colunas"] == []
    r = F.cisalhamento_azimutal(ev, "12:12", x_km=-19.6, y_km=20, raio_km=4, **A)
    assert 6e-3 < r["camada_0_2_km"]["max_sem_emendas_s"] < 12e-3                     # o valor medido aparece aqui


def test_niveis_medios_nao_amostrados_perto_do_radar(cenario):
    ev = cenario(S.chuva_com_celula(6, 0, u=0), S.vento_com_vortice(5, 0), n_volumes=1, **LEVE)
    r = F.cisalhamento_azimutal(ev, "12:00", x_km=5, y_km=0, raio_km=2, **A)
    assert r["camada_3_6_km"]["amostrada"] is False                                  # ausência de medida, não de vórtice


def test_arco_mede_a_linha_e_nao_o_maior_eco(cenario):
    """Regressão: um eco maior ao sul não pode substituir a linha que está sobre o ponto."""
    z = S.linha_em_arco(0, y_centro=15, flecha=14, corda=70, outro=(-15, -45, 22))
    ev = cenario(z, S.vento_com_vortice(20, 0), nb=100, passo_r=1.0, elevacoes=LEVE["elevacoes"])
    a = F.estruturas_lineares(ev, "12:12", x_km=14, y_km=15, raio_km=10)["arco"]
    assert a["encontrado"]
    assert np.hypot(a["ponta_do_arco_km"][0] - 14.4, a["ponta_do_arco_km"][1] - 15) < 8
    assert a["flecha_km"] == pytest.approx(14, abs=4)
    assert a["forma_de_arco"] is True


def test_linha_reta_nao_e_arco(cenario):
    ev = cenario(S.linha_em_arco(0, flecha=0, corda=90), S.vento_com_vortice(20, 0), nb=100, passo_r=1.0, elevacoes=LEVE["elevacoes"])
    a = F.estruturas_lineares(ev, "12:12", x_km=14, y_km=0, raio_km=10)["arco"]
    assert a["encontrado"] and a["forma_de_arco"] is False and a["flecha_km"] < 4


def test_mesh_invalido_perto_do_radar(cenario):
    z = S.chuva_com_celula(40, 0, u=0, pico=65)
    ev = cenario(z, S.vento_com_vortice(5, 0), n_volumes=1)
    perto = F.granizo(ev, "12:00", x_km=5, y_km=0, raio_km=4, **A)
    longe = F.granizo(ev, "12:00", x_km=40, y_km=0, raio_km=6, **A)
    assert perto["mesh_max_mm"] is None and perto["fracao_da_area_com_mesh_valido"] == 0
    assert longe["mesh_max_mm"] > 15


def test_movimento_e_chegada(cenario):
    z = S.chuva_com_celula(-30, 15, u=20, pico=58, raio=5, fundo=20)
    ev = cenario(z, S.vento_com_vortice(20, 0))
    r = F.chegada_prevista(ev, "12:12", *_ll(10, 15), nome="alvo", **A)
    assert r["movimento_eco_m_s"]["u"] == pytest.approx(20, abs=1.5)
    # em 12:12 a célula está em x = -15,6; a borda de 50 dBZ fica a 5*sqrt(2*ln(38/30)) = 3,4 km do centro
    esperado = (10 + 15.6 - 3.4 - 1.0) / (20 * 0.06)
    assert r["locais"]["alvo"]["50_dbz"]["minutos"] == pytest.approx(esperado, abs=3)


def test_sem_movimento_a_chegada_nao_e_inventada(cenario):
    ev = cenario(S.chuva_com_celula(-40, 15), S.vento_com_vortice(20, 0), n_volumes=1)
    with pytest.raises(ValueError, match="sem movimento"):
        F.chegada_prevista(ev, "12:00", *_ll(20, 15), **A)


def test_rastro_grava_arquivos(cenario):
    from pathlib import Path
    ev = cenario(S.chuva_com_celula(-30, 0, pico=60, fundo=25), S.vento_com_vortice(25, 0), centro=(-10, 0), **LEVE)
    r = F.rastro_area_atingida(ev, "12:00", "12:12", limiar_dbz=50, vento_m_s=20, alcance_km=70.0)
    assert r["nucleo"]["mancha_na_area"]["comprimento_km"] > 14.4                     # 12 min a 20 m/s
    assert all(Path(p).stat().st_size > 0 for p in r["arquivos"].values())


def test_bwer_e_cavidade_do_filtro(cenario):
    def z(x, y, h, t):
        d = np.hypot(x - 35, y)
        cav = (d < 2.5) & (h > 2.2) & (h < 5.5)
        return np.where(h < 12, np.where(cav, 15.0, np.where(d < 12, 55.0, 20.0)), np.nan)
    forte = F.bwer(cenario(z, S.vento_com_vortice(20, 0), n_volumes=1), "12:00", x_km=35, y_km=0, raio_km=8, **A)
    assert forte["bwer_validas"] >= 1


def test_cavidade_com_velocidade_nula_e_suspeita(cenario):
    def z(x, y, h, t):
        d = np.hypot(x - 35, y)
        cav = (d < 2.5) & (h > 2.2) & (h < 5.5)
        return np.where(h < 12, np.where(cav, 15.0, np.where(d < 12, 55.0, 20.0)), np.nan)
    r = F.bwer(cenario(z, S.vento_com_vortice(0, 15), n_volumes=1), "12:00", x_km=35, y_km=0, raio_km=8, **A)
    assert r["suspeitas_de_filtro"] >= 1 and r["bwer_validas"] == 0


def test_volume_novo_aparece_sem_reiniciar(cenario, tmp_path):
    """Regressão: em tempo quase real, um volume que chega depois da primeira chamada precisa ser visto."""
    from datetime import datetime
    z, v = S.chuva_com_celula(-30, 0), S.vento_com_vortice(10, 0)
    ev = cenario(z, v, n_volumes=1)
    assert F.volumes_disponiveis(ev)["n_volumes"] == 1
    S.gravar_cenario(tmp_path / "vol", z, v, n_volumes=1, inicio=datetime(2026, 1, 1, 12, 6))
    assert F.volumes_disponiveis(ev)["n_volumes"] == 2


def _ll(x, y):
    from mcp_radar.evento import xy_para_latlon
    return xy_para_latlon(x, y, S.LAT0, S.LON0)

#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sincroniza resultados WRF (D:\\dados_wrf\\Resultados_WRF_YYYYMMDD) com o
repositório GitHub Pages.

v4: adiciona suporte para mapas de risco convectivo (série horária).

Uso:  python sync_wrf.py
"""

import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

# ============================== AJUSTE AQUI ==============================
DADOS = Path(r"D:\dados_wrf")                       # pasta base dos resultados
REPO  = Path(r"D:\WRF")                             # clone local do repositório
RISCO_SRC = Path(r"D:\dados_wrf\mapas_risco")       # pasta dos mapas de risco
REMOTE = "origin"
BRANCH = "main"
# ==========================================================================

VARIAVEIS_CIDADE = ["precip", "temp", "vento"]
ROTULOS_CIDADE = {"precip": "🌧️ Precipitação", "temp": "🌡️ Temperatura", "vento": "💨 Vento"}
VARIAVEIS_MAPA = {
    "Precip": "🌧️ Precipitação",
    "Tmax": "🌡️ Temperatura máxima",
    "Tmean": "🌡️ Temperatura média",
    "Tmin": "🌡️ Temperatura mínima",
    "Wind": "💨 Vento",
}

# Limiares de risco (apenas para exibir na página)
LIMIARES = {
    "CAPE Severo": "1500 J/kg",
    "Shear Severo": "15 m/s",
    "DCAPE Micro": "800 J/kg",
    "Gust Micro": "20 m/s",
    "STP Tornado": "0.5",
    "SRH Tornado": "30 m²/s²",
    "LCL Tornado": "1200 m",
    "CAPE Tornado": "800 J/kg",
    "Score Tornado": "2"
}


def rodada_mais_recente(base: Path) -> Path:
    pastas = sorted(p for p in base.glob("Resultados_WRF_*")
                    if re.fullmatch(r"Resultados_WRF_\d{8}", p.name))
    if not pastas:
        raise SystemExit("Nenhuma pasta Resultados_WRF_YYYYMMDD encontrada em " + str(base))
    return pastas[-1]


def rotulo_data(nome: str) -> str:
    """'Precip_20261001.html' -> '01/10/2026'"""
    m = re.search(r"(\d{4})(\d{2})(\d{2})", nome)
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else nome


def espelhar(src: Path, dst_dir: Path, extensao="*.html") -> list[Path]:
    """Apaga o conteúdo antigo de dst_dir e copia os arquivos de src."""
    if not src.exists():
        print(f"AVISO: pasta não encontrada: {src}")
        return []
    dst_dir.mkdir(parents=True, exist_ok=True)
    for antigo in dst_dir.glob(extensao):
        antigo.unlink()
    copiados = []
    for f in sorted(src.glob(extensao)):
        shutil.copy2(f, dst_dir / f.name)
        copiados.append(f)
    return copiados


def gerar_index(repo: Path, rodada: Path, arquivos_risco: list[Path]) -> None:
    cidades = {}
    for f in sorted(repo.glob("*.html")):
        if f.name == "index.html":
            continue
        m = re.fullmatch(r"(.+)_(precip|temp|vento)\.html", f.name)
        if m:
            cidades.setdefault(m.group(1), {})[m.group(2)] = f.name

    mapas = {}
    for f in sorted((repo / "mapas").glob("*.html")):
        m = re.fullmatch(r"(Precip|Tmax|Tmean|Tmin|Wind)_(\d{8})\.html", f.name)
        if m:
            mapas.setdefault(m.group(1), []).append(f.name)

    # Timestamp para evitar cache do navegador
    ts = int(datetime.now().timestamp())

    h = ["<!DOCTYPE html>", '<html lang="pt-BR">', "<head>",
         '  <meta charset="UTF-8">',
         "  <title>Previsões WRF — CPTEC/INPE</title>",
         "  <style>",
         "    body { font-family: sans-serif; max-width: 900px; margin: 40px auto; padding: 0 20px; color: #222; }",
         "    h1 { color: #1a5fb4; border-bottom: 2px solid #ddd; padding-bottom: 10px; }",
         "    h2 { color: #444; margin-top: 35px; }",
         "    a { display: inline-block; margin: 4px 12px 4px 0; color: #1a5fb4; text-decoration: none; }",
         "    a:hover { text-decoration: underline; }",
         "    table { border-collapse: collapse; margin-top: 10px; }",
         "    td, th { border: 1px solid #ddd; padding: 6px 14px; text-align: center; }",
         "    th { background: #f2f6fc; }",
         "    .risco-container { margin-top: 20px; padding: 15px; background: #fafafa; border: 1px solid #ddd; border-radius: 8px; }",
         "    .risco-select { padding: 8px; font-size: 16px; margin-bottom: 10px; width: 100%; max-width: 400px; }",
         "    iframe { width: 100%; height: 600px; border: 1px solid #ccc; border-radius: 4px; }",
         "    .badge { display: inline-block; background: #e0e7ff; color: #3730a3; padding: 4px 8px; border-radius: 4px; font-size: 0.85em; margin: 2px; }",
         "  </style>", "</head>", "<body>",
         "  <h1>WRF — CPTEC/INPE</h1>",
         f"  <p>Previsão de 7 dias para o Rio Grande do Sul. Rodada de {rotulo_data(rodada.name)}. Escolha a cidade e a variável:</p>"]

    # --- Seção de Mapas de Risco ---
    if arquivos_risco:
        h.append("  <h2>⚠️ Risco de Eventos Convectivos (Série Horária)</h2>")
        h.append("  <p>Mapas baseados nos limiares calibrados para eventos severos no RS:</p>")
        h.append("  <div>")
        for nome, valor in LIMIARES.items():
            h.append(f'    <span class="badge">{nome}: {valor}</span>')
        h.append("  </div>")
        
        h.append('  <div class="risco-container">')
        h.append('    <label for="risco-select"><strong>Selecione o passo de previsão:</strong></label><br>')
        h.append('    <select id="risco-select" class="risco-select" onchange="mudarMapa()">')
        
        # Preenche as opções do dropdown
        for idx, f in enumerate(arquivos_risco):
            # Tenta extrair um rótulo amigável do nome do arquivo, ou usa o nome puro
            nome_exibicao = f.stem.replace('_', ' ').title()
            h.append(f'      <option value="risco/{f.name}?v={ts}">{nome_exibicao}</option>')
        
        h.append('    </select>')
        # O iframe começa com o primeiro mapa
        primeiro_mapa = f"risco/{arquivos_risco[0].name}?v={ts}"
        h.append(f'    <iframe id="risco-frame" src="{primeiro_mapa}" title="Mapa de Risco"></iframe>')
        h.append('  </div>')
        
        # JavaScript para trocar o iframe
        h.append("""  <script>
    function mudarMapa() {
        var select = document.getElementById("risco-select");
        var frame = document.getElementById("risco-frame");
        frame.src = select.value;
    }
  </script>""")

    # --- Seção de Cidades ---
    if cidades:
        h.append("  <h2>📍 Previsão por município</h2>")
        for cidade, vars_ in cidades.items():
            h.append(f"  <h2>{cidade.replace('_', ' ')}</h2>")
            for v in VARIAVEIS_CIDADE:
                if v in vars_:
                    h.append(f'  <a href="{vars_[v]}?v={ts}">{ROTULOS_CIDADE[v]}</a>')

    # --- Seção de Mapas do Estado ---
    if mapas:
        h.append("  <h2>🗺️ Mapas do estado do RS</h2>")
        for var, rotulo in VARIAVEIS_MAPA.items():
            if var not in mapas:
                continue
            h.append(f"  <h2>{rotulo}</h2>")
            h.append("  <table><tr>" +
                     "".join(f"<th>{rotulo_data(n)}</th>" for n in mapas[var]) +
                     "</tr><tr>" +
                     "".join(f'<td><a href="mapas/{n}?v={ts}">abrir</a></td>' for n in mapas[var]) +
                     "</tr></table>")

    h += ["</body>", "</html>", ""]
    (repo / "index.html").write_text("\n".join(h), encoding="utf-8")


def git(repo: Path, *args, check=True) -> subprocess.CompletedProcess:
    """Executa um comando git e retorna o resultado."""
    r = subprocess.run(["git", "-C", str(repo), *args],
                       capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit(f"ERRO no git {' '.join(args)}:\n{r.stderr}")
    return r


def main() -> None:
    rodada = rodada_mais_recente(DADOS)
    print(f"Rodada: {rodada.name}")

    # 1. Copia gráficos e mapas padrão
    graficos = rodada / "Graficos_Plotly" / "HTML"
    mapas_src = rodada / "Mapas_Plotly" / "HTML"
    
    n1 = espelhar(graficos, REPO)
    n2 = espelhar(mapas_src, REPO / "mapas")
    print(f"Gráficos copiados: {len(n1)} | Mapas copiados: {len(n2)}")

    # 2. Copia os mapas de risco
    n3 = espelhar(RISCO_SRC, REPO / "risco")
    print(f"Mapas de risco copiados: {len(n3)}")
    
    if n2:
        datas = sorted({rotulo_data(f.name) for f in n2})
        print(f"Datas nos mapas: {', '.join(datas)}")

    # 3. Gera o index.html
    gerar_index(REPO, rodada, n3)

    # 4. Git Commit & Push
    git(REPO, "config", "user.name", check=False)
    git(REPO, "config", "user.email", check=False)

    git(REPO, "add", "-A")
    
    status = git(REPO, "status", "--porcelain").stdout.strip()
    
    if not status:
        print("Nenhuma alteração detectada nos arquivos.")
        return

    print(f"Alterações detectadas em {len(status.splitlines())} arquivos. Realizando commit...")
    
    commit_res = git(REPO, "commit", "-m", f"sync {rodada.name} com mapas de risco ({datetime.now():%Y-%m-%d %H:%M})", check=False)
    
    if commit_res.returncode != 0:
        if "nothing to commit" in commit_res.stdout or "nothing to commit" in commit_res.stderr:
            print("Nada novo para commitar.")
            return
        else:
            raise SystemExit(f"Erro no commit:\n{commit_res.stderr}")

    print("Enviando para o GitHub...")
    push_res = git(REPO, "push", REMOTE, BRANCH, check=False)
    
    if push_res.returncode != 0:
        raise SystemExit(f"Erro no push:\n{push_res.stderr}")
        
    print("✅ Enviado ao GitHub com sucesso! O site atualizará em ~1 a 2 minutos.")

if __name__ == "__main__":
    main()
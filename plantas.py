import arcade
import math
import random
import io
import os
import time

import cairosvg
from PIL import Image, ImageOps


ALTURA_MIN_PLANTA = 1 / 4
ALTURA_MAX_PLANTA = 5 / 8

COR_CAULE_BASE_PADRAO = "#006633"
COR_CAULE_TOPO_PADRAO = "#3cbe00"

COR_CAULE_BASE_NOTURNO = "#5A5A5A"
COR_CAULE_TOPO_NOTURNO = "#888888"

LARGURA_MAX_CAULE = 1 / 7
LARGURA_STROKE_FATOR = 1 / 100

ESCALA_FOLHA_VW = 0.02
ESCALA_COGUMELO_VW = 0.04

MARGEM_FOLHA_VW = 0.009
DESLOCAMENTO_COGUMELO_Y_FATOR = 0.08
PASSOS_CRESCIMENTO_PLANTA = 6
ESCALA_RENDER_PLANTA = 0.6
ALTURA_RENDER_PLANTA_MIN_PX = 140
ALTURA_RENDER_PLANTA_MAX_PX = 760

INCLINACAO_MAX_GRAUS_COGUMELO = 5.0


def _hex_para_rgb(hex_color: str):
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i + 2], 16) for i in (0, 2, 4))


def _carregar_textura_folha(caminho: str, flip: bool):
    try:
        img = Image.open(caminho).convert("RGBA")
        if flip:
            img = ImageOps.mirror(img)
        nome = f"folha_{'flip' if flip else 'normal'}_{random.random()}"
        return arcade.Texture(name=nome, image=img)
    except Exception as e:
        return None


def _gerar_dados_planta(
    altura_caule: float,
    largura_janela: float,
    altura_janela: float,
    stroke_px: float
):
    largura_util = largura_janela * LARGURA_MAX_CAULE
    margin = stroke_px

    vb_w = largura_util + stroke_px * 2
    vb_h = altura_caule + stroke_px * 2

    r = altura_caule * 0.07
    r = max(r, stroke_px * 1.2)
    r = min(r, largura_util * 0.18)

    altura_norm = (
        altura_caule - altura_janela * ALTURA_MIN_PLANTA
    ) / max(
        altura_janela * (ALTURA_MAX_PLANTA - ALTURA_MIN_PLANTA),
        1
    )

    num_us = 1 if altura_norm < 0.5 else 2

    x_esq = margin + r
    x_dir = vb_w - margin - r

    x_topo = vb_w / 2
    y_topo = margin
    y_base = vb_h - margin

    altura_v_total = (y_base - y_topo) - num_us * 2 * r

    if num_us == 1:
        seg_inicial = altura_v_total * 0.65
        segs_v = [seg_inicial, altura_v_total - seg_inicial]
    else:
        seg_inicial = altura_v_total * 0.45
        seg_meio = altura_v_total * 0.15
        seg_final = altura_v_total - seg_inicial - seg_meio
        segs_v = [seg_inicial, seg_meio, seg_final]

    segmento_topo_articulado = max(stroke_px * 3.0, altura_caule * 0.14)
    segmento_topo_articulado = min(segmento_topo_articulado, segs_v[0] * 0.85)
    segmento_topo_articulado = max(stroke_px * 1.5, segmento_topo_articulado)

    x = x_topo
    y = y_topo
    path_d = f"M {x:.3f},{y:.3f}"
    path_d_sem_topo = f"M {x:.3f},{(y + segmento_topo_articulado):.3f}"

    direcao = random.choice([-1, 1])
    comprimento_total = 0.0

    for i in range(num_us):
        seg_v = segs_v[i]
        y_c1 = y + seg_v

        path_d += f" V {y_c1:.3f}"
        path_d_sem_topo += f" V {y_c1:.3f}"
        comprimento_total += seg_v

        if direcao > 0:
            path_d += f" A {r:.3f},{r:.3f} 0 0,0 {(x + r):.3f},{(y_c1 + r):.3f}"
            path_d_sem_topo += f" A {r:.3f},{r:.3f} 0 0,0 {(x + r):.3f},{(y_c1 + r):.3f}"
        else:
            path_d += f" A {r:.3f},{r:.3f} 0 0,1 {(x - r):.3f},{(y_c1 + r):.3f}"
            path_d_sem_topo += f" A {r:.3f},{r:.3f} 0 0,1 {(x - r):.3f},{(y_c1 + r):.3f}"
        comprimento_total += 0.5 * math.pi * r

        if direcao > 0:
            x_h_fim = random.uniform(x_dir * 0.80, x_dir)
        else:
            x_h_fim = random.uniform(x_esq, x_esq + (x_dir - x_esq) * 0.20)

        x_h_antes = x_h_fim - r * direcao
        path_d += f" H {x_h_antes:.3f}"
        path_d_sem_topo += f" H {x_h_antes:.3f}"
        x_apos_arco1 = x + r * direcao
        comprimento_total += abs(x_h_antes - x_apos_arco1)

        if direcao > 0:
            path_d += f" A {r:.3f},{r:.3f} 0 0,1 {x_h_fim:.3f},{(y_c1 + 2*r):.3f}"
            path_d_sem_topo += f" A {r:.3f},{r:.3f} 0 0,1 {x_h_fim:.3f},{(y_c1 + 2*r):.3f}"
        else:
            path_d += f" A {r:.3f},{r:.3f} 0 0,0 {x_h_fim:.3f},{(y_c1 + 2*r):.3f}"
            path_d_sem_topo += f" A {r:.3f},{r:.3f} 0 0,0 {x_h_fim:.3f},{(y_c1 + 2*r):.3f}"
        comprimento_total += 0.5 * math.pi * r

        x = x_h_fim
        y = y_c1 + 2 * r
        direcao *= -1

    path_d += f" V {y_base:.3f}"
    path_d_sem_topo += f" V {y_base:.3f}"
    comprimento_total += (y_base - y)

    x_topo_norm = x_topo / vb_w

    return (
        path_d,
        path_d_sem_topo,
        vb_w,
        vb_h,
        x_topo_norm,
        comprimento_total,
        y_base,
        y_topo,
        segmento_topo_articulado,
    )


class Planta:

    NUM_PLANTAS = 2

    def __init__(
        self,
        x: float,
        altura_janela: float,
        largura_janela: float,
        estado: str = "padrao"
    ):
        self.x = float(x)
        self.altura_janela = altura_janela
        self.largura_janela = largura_janela
        self.estado = estado

        self.altura_caule = random.uniform(
            altura_janela * ALTURA_MIN_PLANTA,
            altura_janela * ALTURA_MAX_PLANTA,
        )

        self.stroke = largura_janela * LARGURA_STROKE_FATOR
        self.progresso_crescimento = 0.0

        self.a_desaparecer = False
        self.folha_visivel = True
        self.removida = False

        if self.estado == "noturno":
            self.cor_base = COR_CAULE_BASE_NOTURNO
            self.cor_topo = COR_CAULE_TOPO_NOTURNO
        else:
            self.cor_base = COR_CAULE_BASE_PADRAO
            self.cor_topo = COR_CAULE_TOPO_PADRAO

        self.cor_topo_rgb = _hex_para_rgb(self.cor_topo)

        (
            self.path_d,
            self.path_d_sem_topo,
            self.vb_w,
            self.vb_h,
            self.x_offset,
            self.comprimento_total,
            self.y_base,
            self.y_topo,
            self.segmento_topo_articulado,
        ) = _gerar_dados_planta(
            self.altura_caule, self.largura_janela, self.altura_janela, self.stroke
        )

        self._cache_texturas_planta = {}
        self._textura_base_articulada = None
        self._indice_textura_planta = -1
        self.textura = None
        self._atualizar_textura_planta()

        self._sprite_caule = arcade.Sprite()
        self._sprite_folha = arcade.Sprite()
        self.folha_esquerda = random.random() < 0.5
        self.textura_folha = self._carregar_folha()

        self._balanco_estado = 0.0
        self._balanco_factor = 1.0
        self._balanco_fase = 0.0
        self._balanco_freq = 1.0
        self._balanco_resposta = 0.15
        self._balanco_ruido = 0.65
        self._tempo_anterior = time.perf_counter()

    def iniciar_desaparecimento(self):
        self.a_desaparecer = True

    def _renderizar_textura_planta(self, progresso: float, path_d: str = None) -> arcade.Texture:
        try:
            if path_d is None:
                path_d = self.path_d

            dash_array_str = f'stroke-dasharray="{self.comprimento_total:.3f} {self.comprimento_total:.3f}"'
            offset_val = -self.comprimento_total * (1.0 - progresso)
            dash_offset_str = f'stroke-dashoffset="{offset_val:.3f}"'

            svg = f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.vb_w:.3f} {self.vb_h:.3f}">
  <defs>
    <linearGradient id="gp" x1="0" y1="{self.y_base:.3f}" x2="0" y2="{self.y_topo:.3f}" gradientUnits="userSpaceOnUse">
      <stop offset="0" stop-color="{self.cor_base}"/>
      <stop offset="0.56" stop-color="{self.cor_topo}"/>
    </linearGradient>
  </defs>

  <path
        d="{path_d}"
    fill="none"
    stroke="url(#gp)"
    stroke-width="{self.stroke:.3f}"
    stroke-linecap="round"
    stroke-linejoin="round"
    {dash_array_str}
    {dash_offset_str}
  />
</svg>'''

            svg_bytes = svg.encode("utf-8")
            altura_px = int(self.altura_caule * ESCALA_RENDER_PLANTA)
            altura_px = max(
                ALTURA_RENDER_PLANTA_MIN_PX,
                min(ALTURA_RENDER_PLANTA_MAX_PX, altura_px)
            )

            png_bytes = cairosvg.svg2png(
                bytestring=svg_bytes,
                output_height=altura_px
            )

            img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")

            textura = arcade.Texture(
                name=f"planta_{id(self)}_{progresso:.3f}",
                image=img,
            )

            return textura

        except Exception as e:
            return None

    def _carregar_folha(self):
        diretorio = os.path.dirname(os.path.abspath(__file__))
        nome_img = "cogumelo.png" if self.estado == "noturno" else "folha.png"
        caminho = os.path.join(diretorio, "assets", "imgs", nome_img)

        if not os.path.exists(caminho):
            return None

        return _carregar_textura_folha(caminho, flip=self.folha_esquerda)

    def _indice_progresso_planta(self):
        indice = int(round(self.progresso_crescimento * PASSOS_CRESCIMENTO_PLANTA))
        return max(0, min(PASSOS_CRESCIMENTO_PLANTA, indice))

    def _obter_textura_planta_por_indice(self, indice):
        textura = self._cache_texturas_planta.get(indice)

        if textura is not None:
            return textura

        progresso_discreto = indice / PASSOS_CRESCIMENTO_PLANTA
        textura = self._renderizar_textura_planta(progresso_discreto)

        if textura is not None:
            self._cache_texturas_planta[indice] = textura

        return textura

    def _atualizar_textura_planta(self):
        indice = self._indice_progresso_planta()

        if indice == self._indice_textura_planta:
            return

        self._indice_textura_planta = indice
        self.textura = self._obter_textura_planta_por_indice(indice)

    def _obter_textura_base_articulada(self):
        if self._textura_base_articulada is not None:
            return self._textura_base_articulada

        self._textura_base_articulada = self._renderizar_textura_planta(
            1.0,
            path_d=self.path_d_sem_topo,
        )

        return self._textura_base_articulada

    def atualizar(self):
        velocidade_desenho = 0.08

        if not self.a_desaparecer:
            if self.progresso_crescimento < 1.0:
                self.progresso_crescimento += velocidade_desenho
                if self.progresso_crescimento >= 1.0:
                    self.progresso_crescimento = 1.0
        else:
            if self.folha_visivel:
                self.folha_visivel = False
            else:
                self.progresso_crescimento -= velocidade_desenho
                if self.progresso_crescimento <= 0.0:
                    self.progresso_crescimento = 0.0
                    self.removida = True

        self._atualizar_textura_planta()

    def desenhar(self, direcao_vento=0.0):
        if not self.textura:
            return

        cogumelo_ativo = (
            self.estado == "noturno"
            and self.progresso_crescimento >= 1.0
            and self.folha_visivel
        )

        tc = self.textura
        if cogumelo_ativo:
            textura_base = self._obter_textura_base_articulada()
            if textura_base is not None:
                tc = textura_base

        proporcao = tc.width / tc.height
        alt_final = self.altura_caule
        larg_final = alt_final * proporcao

        caule_center_x = self.x - (self.x_offset - 0.5) * larg_final
        caule_center_y = (alt_final / 2) - (alt_final * 0.07)

        sprite_c = self._sprite_caule
        sprite_c.texture = tc
        sprite_c.width = larg_final
        sprite_c.height = alt_final
        sprite_c.center_x = caule_center_x
        sprite_c.center_y = caule_center_y
        sprite_c.angle = 0.0
        arcade.draw_sprite(sprite_c)

        angle_graus = 0.0

        if self.progresso_crescimento >= 1.0 and self.folha_visivel:
            t = time.perf_counter()
            dt = max(0.0, min(0.1, t - self._tempo_anterior))
            self._tempo_anterior = t

            vento_abs = abs(float(direcao_vento))

            base_alvo = float(direcao_vento) * self._balanco_factor * 0.35
            freq_dinamica = self._balanco_freq * (0.4 + vento_abs * 14)
            amplitude = self._balanco_ruido * (0.2 + vento_abs * 6.5)
            ruido = math.sin(t * freq_dinamica + self._balanco_fase) * amplitude
            alvo = base_alvo + ruido

            resposta = self._balanco_resposta * min(1.0, dt * 60.0)
            self._balanco_estado += (alvo - self._balanco_estado) * resposta

            angle_graus = -self._balanco_estado * INCLINACAO_MAX_GRAUS_COGUMELO

        if cogumelo_ativo and self.textura_folha:
            larg_cogumelo = self.largura_janela * ESCALA_COGUMELO_VW
            prop_cogumelo = self.textura_folha.height / self.textura_folha.width
            alt_cogumelo = larg_cogumelo * prop_cogumelo

            sprite_f = self._sprite_folha
            sprite_f.texture = self.textura_folha
            sprite_f.width = larg_cogumelo
            sprite_f.height = alt_cogumelo
            sprite_f.angle = angle_graus

            borda_sup_caule = self.altura_caule * 0.93
            margem_norm = (self.y_topo + self.segmento_topo_articulado) / self.vb_h
            topo_y = borda_sup_caule - margem_norm * self.altura_caule 
            
            topo_y += alt_cogumelo * 0.42
            
            topo_x = self.x

            sprite_f.center_x = topo_x
            sprite_f.center_y = topo_y

            arcade.draw_sprite(sprite_f)

        elif self.textura_folha and self.progresso_crescimento >= 1.0 and self.folha_visivel:
            topo_x = self.x
            topo_y = self.altura_caule - (self.altura_caule * 0.07)

            larg_folha = self.largura_janela * ESCALA_FOLHA_VW
            prop_folha = self.textura_folha.height / self.textura_folha.width
            alt_folha = larg_folha * prop_folha
            margem_px = self.largura_janela * MARGEM_FOLHA_VW

            sprite_f = self._sprite_folha
            sprite_f.texture = self.textura_folha
            sprite_f.width = larg_folha
            sprite_f.height = alt_folha

            pivot_y = topo_y - alt_folha
            dy = alt_folha / 2

            if self.folha_esquerda:
                pivot_x = topo_x - margem_px
                dx = -larg_folha / 2
            else:
                pivot_x = topo_x + margem_px
                dx = larg_folha / 2

            theta = math.radians(-angle_graus)
            dx_rot = dx * math.cos(theta) - dy * math.sin(theta)
            dy_rot = dx * math.sin(theta) + dy * math.cos(theta)

            sprite_f.center_x = pivot_x + dx_rot
            sprite_f.center_y = pivot_y + dy_rot
            sprite_f.angle = angle_graus

            arcade.draw_sprite(sprite_f)


def criar_plantas(
    altura_janela: float,
    largura_janela: float,
    estado: str = "padrao",
    num_plantas: int = None,
) -> list[Planta]:
    if num_plantas is None:
        num_plantas = Planta.NUM_PLANTAS

    margem = largura_janela * 0.05
    zona = largura_janela - 2 * margem
    plantas = []

    for i in range(num_plantas):
        x_min = margem + i * (zona / num_plantas)
        x_max = margem + (i + 1) * (zona / num_plantas)
        x = random.uniform(x_min, x_max)

        plantas.append(
            Planta(x, altura_janela, largura_janela, estado)
        )

    return plantas
from email.mime import base

import arcade
import os
import random
import math
import time

import vento

INCLINACAO_MAX_GRAUS = 10.0
ESCALA_ALTURA = 0.20 
QUANTIDADE_TUROS = 60 

class Relva:
    def __init__(self, largura_janela, altura_janela):
        self.largura_janela = largura_janela
        self.altura_janela = altura_janela
        self.tufos = arcade.SpriteList()
        self._tempo_anterior = time.perf_counter()

        diretorio = os.path.dirname(os.path.abspath(__file__))
        caminho = os.path.join(diretorio, "assets", "imgs", "relva.png")
        
        if not os.path.exists(caminho):
            return

        textura = arcade.load_texture(caminho)
        proporcao = textura.width / textura.height

        alt_fixa = altura_janela * ESCALA_ALTURA
        larg_fixa = alt_fixa * proporcao

        passo = largura_janela / QUANTIDADE_TUROS

        for i in range(QUANTIDADE_TUROS):
            sprite = arcade.Sprite()
            sprite.texture = textura
            sprite.width = larg_fixa
            sprite.height = alt_fixa
            
            sprite.center_x = (i * passo) + (passo / 2)
            
            sprite.center_y = -10 
            
            sprite.properties = {
                "factor": random.uniform(0.75, 1.30),
                "fase": random.uniform(0.0, math.tau),
                "freq": random.uniform(0.45, 1.50),
                "resposta": random.uniform(0.10, 0.30),
                "estado": 0.0,
                "ruido": random.uniform(0.40, 0.90),
            }
            self.tufos.append(sprite)

    def desenhar(self, direcao_vento):
        t = time.perf_counter()
        dt = max(0.0, min(0.1, t - self._tempo_anterior))
        self._tempo_anterior = t

        for sprite in self.tufos:
            props = sprite.properties

            vento = abs(float(direcao_vento))

            base = float(direcao_vento) * props["factor"]

            freq_dinamica = props["freq"] * (0.4 + vento * 8)

            amplitude = props["ruido"] * (0.2 + vento * 6.5)

            ruido = math.sin(
                t * freq_dinamica + props["fase"]
            ) * amplitude

            alvo = base + ruido

            resposta = props["resposta"] * min(1.0, dt * 60.0)
            props["estado"] = props["estado"] + (alvo - props["estado"]) * resposta

            sprite.angle = -props["estado"] * INCLINACAO_MAX_GRAUS
        
        self.tufos.draw()
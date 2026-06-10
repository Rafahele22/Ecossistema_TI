import os
import urllib.request
from collections import namedtuple

import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision


MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blaze_face_full_range.tflite")
MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_full_range/float16/latest/blaze_face_full_range.tflite"
CASCADE_FACE_PATH = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")

POSE_MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pose_landmarker_lite.task")
POSE_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"

BINS_COR = 32
BRILHO_MIN_PIXEL = 60
SATURACAO_MIN_PIXEL = 30
BRILHO_MIN_FINAL = 120
BRILHO_ALVO_COR = 170
GANHO_MAX_CLAREAMENTO = 1.8

MIN_LADO_QUADRADO = 5
PERCENTIL_SATURACAO = 65
SATURACAO_MIN_DOMINANTE = 45
SATURACAO_LIMIAR_NEUTRO = 55
FRACAO_MIN_PIXEIS_SATURADOS = 0.28
MIN_DETECAO_CONFIANCA = 0.5 
ALFA_SUAVIZACAO_COR = 0.35


Pessoa = namedtuple("Pessoa", ["id", "x", "cor"])


def _env_int(nome: str, padrao: int) -> int:
    try:
        return int(os.getenv(nome, str(padrao)))
    except (TypeError, ValueError):
        return int(padrao)


def _env_float(nome: str, padrao: float) -> float:
    try:
        return float(os.getenv(nome, str(padrao)))
    except (TypeError, ValueError):
        return float(padrao)


MIN_DETECAO_CONFIANCA = max(
    0.05,
    min(0.99, _env_float("DETECTOR_MIN_CONFIANCA", MIN_DETECAO_CONFIANCA))
)

FACE_AREA_MIN_RELATIVA = max(
    0.0,
    _env_float("DETECTOR_FACE_AREA_MIN_REL", 0.0005) 
)

IOU_LIMIAR_DUPLICADA = max(
    0.0,
    min(1.0, _env_float("DETECTOR_IOU_DUPLICADA", 0.35))
)

DIST_X_LIMIAR_DUPLICADA = max(
    0.0,
    min(1.0, _env_float("DETECTOR_DIST_X_DUPLICADA", 0.005))  
)

FRAMES_CONFIRMACAO_PESSOA = max(
    1,
    _env_int("DETECTOR_FRAMES_CONFIRMACAO", 3)
)

CAMERA_LARGURA = max(
    160,
    _env_int("CAMERA_LARGURA", 1280)
)

CAMERA_ALTURA = max(
    120,
    _env_int("CAMERA_ALTURA", 720)
)

CAMERA_REABRIR_APOS_FALHAS = max(
    3,
    _env_int("CAMERA_REABRIR_APOS_FALHAS", 8)
)

OPENCV_FACE_MIN_NEIGHBORS = max(
    2,
    _env_int("OPENCV_FACE_MIN_NEIGHBORS", 5)
)

OPENCV_FACE_MIN_LADO = max(
    20,
    _env_int("OPENCV_FACE_MIN_LADO", 40)
)

OPENCV_FACE_SCALE_FACTOR = max(
    1.01,
    _env_float("OPENCV_FACE_SCALE_FACTOR", 1.1)
)


def _parse_camera_indices(valor: str):
    indices = []

    for token in str(valor).split(","):
        token = token.strip()

        if not token:
            continue

        try:
            indice = int(token)
        except ValueError:
            continue

        if indice not in indices:
            indices.append(indice)

    if not indices:
        indices = [0]

    return indices


def _erro_incompativel_mediapipe(texto: str) -> bool:
    texto = str(texto).lower()

    return (
        "tensors_to_detections_calculator" in texto
        or "raw_box_tensor" in texto
        or "num_boxes" in texto
        or "ret_check failure" in texto
    )


def _cor_predominante(pixels_bgr):
    if pixels_bgr is None or len(pixels_bgr) == 0:
        return None

    pixels = pixels_bgr.astype(np.uint8)
    hsv = cv2.cvtColor(
        pixels.reshape(-1, 1, 3),
        cv2.COLOR_BGR2HSV
    ).reshape(-1, 3)

    brilho = hsv[:, 2].astype(np.int32)
    sat = hsv[:, 1].astype(np.int32)

    mask_brilho = brilho >= BRILHO_MIN_PIXEL
    candidatos = pixels[mask_brilho]
    sat_candidatos = sat[mask_brilho]

    if len(candidatos) == 0:
        candidatos = pixels
        sat_candidatos = sat

    if len(sat_candidatos) > 0:
        sat_limite = max(
            SATURACAO_MIN_DOMINANTE,
            int(np.percentile(sat_candidatos, PERCENTIL_SATURACAO))
        )

        mask_sat = sat_candidatos >= sat_limite
        sat_mediana = float(np.median(sat_candidatos))
        fracao_sat = float(np.count_nonzero(mask_sat)) / float(len(sat_candidatos))

        if (
            np.any(mask_sat)
            and sat_mediana >= SATURACAO_LIMIAR_NEUTRO
            and fracao_sat >= FRACAO_MIN_PIXEIS_SATURADOS
        ):
            candidatos = candidatos[mask_sat]

    candidatos_i32 = candidatos.astype(np.int32)

    mediana = np.median(candidatos_i32, axis=0)
    b, g, r = [int(v) for v in mediana]

    b = min(255, (b // BINS_COR) * BINS_COR + (BINS_COR // 2))
    g = min(255, (g // BINS_COR) * BINS_COR + (BINS_COR // 2))
    r = min(255, (r // BINS_COR) * BINS_COR + (BINS_COR // 2))

    maximo = max(r, g, b)
    if maximo < BRILHO_MIN_FINAL:
        if maximo == 0:
            r = g = b = BRILHO_MIN_FINAL
        else:
            escala = BRILHO_MIN_FINAL / maximo
            r = int(min(255, r * escala))
            g = int(min(255, g * escala))
            b = int(min(255, b * escala))

    maximo = max(r, g, b)
    if maximo < BRILHO_ALVO_COR:
        if maximo == 0:
            r = g = b = BRILHO_ALVO_COR
        else:
            ganho = min(GANHO_MAX_CLAREAMENTO, BRILHO_ALVO_COR / maximo)
            r = int(min(255, r * ganho))
            g = int(min(255, g * ganho))
            b = int(min(255, b * ganho))

    return (r, g, b)


def _suavizar_cor(cor_anterior, cor_atual):
    if cor_atual is None:
        return cor_anterior

    if cor_anterior is None:
        return cor_atual

    return tuple(
        int(round(cor_anterior[i] * (1.0 - ALFA_SUAVIZACAO_COR) + cor_atual[i] * ALFA_SUAVIZACAO_COR))
        for i in range(3)
    )


def _estimar_quadrado_torso(fx_min, fy_min, fw, fh, largura_frame, altura_frame):
    centro_torso_x = fx_min + fw // 2
    centro_torso_y = fy_min + fh + int(fh * 1.5)
    lado_torso = int(fw * 1.5)

    if lado_torso < MIN_LADO_QUADRADO:
        return None

    meio_lado = lado_torso // 2

    qx_min = max(0, centro_torso_x - meio_lado)
    qy_min = max(0, centro_torso_y - meio_lado)
    qx_max = min(largura_frame, qx_min + lado_torso)
    qy_max = min(altura_frame, qy_min + lado_torso)

    qx_min = max(0, qx_max - lado_torso)
    qy_min = max(0, qy_max - lado_torso)

    qx_min = max(0, min(largura_frame - 1, qx_min))
    qx_max = max(0, min(largura_frame, qx_max))
    qy_min = max(0, min(altura_frame - 1, qy_min))
    qy_max = max(0, min(altura_frame, qy_max))

    if qx_max - qx_min < MIN_LADO_QUADRADO or qy_max - qy_min < MIN_LADO_QUADRADO:
        return None

    return (qx_min, qy_min, qx_max, qy_max)


def _bbox_iou(bbox_a, bbox_b):
    if bbox_a is None or bbox_b is None:
        return 0.0

    ax1, ay1, ax2, ay2 = bbox_a
    bx1, by1, bx2, by2 = bbox_b

    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)

    iw = max(0, ix2 - ix1)
    ih = max(0, iy2 - iy1)
    intersecao = float(iw * ih)

    area_a = float(max(0, ax2 - ax1) * max(0, ay2 - ay1))
    area_b = float(max(0, bx2 - bx1) * max(0, by2 - by1))
    uniao = area_a + area_b - intersecao

    if uniao <= 0.0:
        return 0.0

    return intersecao / uniao


def _deduplicar_deteccoes(deteccoes):
    deteccoes_aceites = []

    for det in sorted(deteccoes, key=lambda d: d.get("score", 0.0), reverse=True):
        duplicada = False

        for aceite in deteccoes_aceites:
            iou = _bbox_iou(det.get("face_bbox"), aceite.get("face_bbox"))

            if iou >= IOU_LIMIAR_DUPLICADA:
                duplicada = True
                break

        if not duplicada:
            deteccoes_aceites.append(det)

    return sorted(deteccoes_aceites, key=lambda d: d["x"])


class Detector:
    def __init__(self, num_poses=5, mostrar_camera_debug=False):
        self._max_pessoas = max(1, int(num_poses))
        self._detector_tipo = os.getenv("DETECTOR_TIPO", "pose").lower()
        if self._detector_tipo not in ["pose", "face", "opencv"]:
            self._detector_tipo = "pose"

        if self._detector_tipo == "pose":
            if not os.path.exists(POSE_MODEL_PATH):
                urllib.request.urlretrieve(POSE_MODEL_URL, POSE_MODEL_PATH)
        else:
            if not os.path.exists(MODEL_PATH):
                urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)

        self._running_mode = vision.RunningMode.VIDEO
        self._detector = self._criar_detector(self._running_mode)
        self._timestamp = 0
        self._ultimo_frame = None
        self._ultimas_amostras_cor = []
        self._mostrar_camera_debug = mostrar_camera_debug
        self._cores_suavizadas_slots = []
        self._proximo_id = 0
        self._pessoas_rastreadas = []
        self._falhas_detector = 0
        self._detector_desativado = False
        self._erro_detector_reportado = False
        self._modo_fallback_ativado = False
        self._erro_janela_debug_reportado = False
        self._camera_indices = _parse_camera_indices(
            os.getenv("CAMERA_INDICES", "0,1,2")
        )
        self._falhas_camera_consecutivas = 0
        self._camera_indice_ativo = None
        self._camera_backend_ativo = None
        self._modo_fallback_opencv = False
        self._erro_fallback_opencv_reportado = False
        self._face_cascade = None

        self.cap = None
        self._abrir_camera()
        self._inicializar_fallback_opencv()


    def _inicializar_fallback_opencv(self):
        try:
            if not os.path.exists(CASCADE_FACE_PATH):
                if not self._erro_fallback_opencv_reportado:
                    self._erro_fallback_opencv_reportado = True
                return False

            cascade = cv2.CascadeClassifier(CASCADE_FACE_PATH)
            if cascade.empty():
                if not self._erro_fallback_opencv_reportado:
                    self._erro_fallback_opencv_reportado = True
                return False

            self._face_cascade = cascade
            return True

        except Exception as e:
            if not self._erro_fallback_opencv_reportado:
                self._erro_fallback_opencv_reportado = True
            return False

    def _ativar_fallback_opencv(self, motivo: str):
        if self._modo_fallback_opencv:
            return

        if self._face_cascade is None and not self._inicializar_fallback_opencv():
            return

        self._modo_fallback_opencv = True

    def _detetar_opencv(self, frame):
        if self._face_cascade is None:
            return []

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self._face_cascade.detectMultiScale(
            gray,
            scaleFactor=OPENCV_FACE_SCALE_FACTOR,
            minNeighbors=OPENCV_FACE_MIN_NEIGHBORS,
            minSize=(OPENCV_FACE_MIN_LADO, OPENCV_FACE_MIN_LADO),
        )

        h, w = frame.shape[:2]
        deteccoes = []

        for (fx_min, fy_min, fw, fh) in faces:
            fx_max = min(w, fx_min + fw)
            fy_max = min(h, fy_min + fh)

            x_centro = (fx_min + fw / 2) / max(1, w)

            cor = None
            quadrado = _estimar_quadrado_torso(fx_min, fy_min, fw, fh, w, h)
            if quadrado is not None:
                qx_min, qy_min, qx_max, qy_max = quadrado
                regiao = frame[qy_min:qy_max, qx_min:qx_max]
                if regiao.size:
                    cor = _cor_predominante(regiao.reshape(-1, 3))

            deteccoes.append({
                "x": x_centro,
                "cor": cor,
                "bbox": quadrado,
                "face_bbox": (fx_min, fy_min, fx_max, fy_max),
                "score": 1.0,
            })

        return deteccoes

    def _abrir_camera(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None

        if os.name == "nt":
            backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, None]
        else:
            backends = [None]

        for indice in self._camera_indices:
            for backend in backends:
                if backend is None:
                    cap = cv2.VideoCapture(indice)
                else:
                    cap = cv2.VideoCapture(indice, backend)

                if not cap.isOpened():
                    cap.release()
                    continue

                cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_LARGURA)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_ALTURA)

                ok, frame = cap.read()
                if not ok or frame is None:
                    cap.release()
                    continue

                self.cap = cap
                self._camera_indice_ativo = indice
                self._camera_backend_ativo = backend
                self._falhas_camera_consecutivas = 0

                return True

        self.cap = None
        self._camera_indice_ativo = None
        self._camera_backend_ativo = None
        return False

    def _ler_frame_camera(self):
        if self.cap is None:
            if not self._abrir_camera():
                return False, None

        ok, frame = self.cap.read()

        if ok and frame is not None:
            self._falhas_camera_consecutivas = 0
            return True, frame

        self._falhas_camera_consecutivas += 1

        if self._falhas_camera_consecutivas >= CAMERA_REABRIR_APOS_FALHAS:
            self._abrir_camera()

        return False, None

    def _criar_detector(self, running_mode):
        if self._detector_tipo == "pose":
            base_options = python.BaseOptions(model_asset_path=POSE_MODEL_PATH)
            options = vision.PoseLandmarkerOptions(
                base_options=base_options,
                running_mode=running_mode,
                num_poses=self._max_pessoas,
                min_pose_detection_confidence=MIN_DETECAO_CONFIANCA,
            )
            return vision.PoseLandmarker.create_from_options(options)
        else:
            base_options = python.BaseOptions(model_asset_path=MODEL_PATH)
            options = vision.FaceDetectorOptions(
                base_options=base_options,
                running_mode=running_mode,
                min_detection_confidence=MIN_DETECAO_CONFIANCA,
            )
            return vision.FaceDetector.create_from_options(options)

    def _detetar_mediapipe(self, mp_image):
        if self._running_mode == vision.RunningMode.VIDEO:
            resultado = self._detector.detect_for_video(mp_image, self._timestamp)
            self._timestamp += 33
            return resultado

        return self._detector.detect(mp_image)

    def _ativar_fallback_image_mode(self):
        self._running_mode = vision.RunningMode.IMAGE
        self._detector = self._criar_detector(self._running_mode)
        self._timestamp = 0
        self._modo_fallback_ativado = True

    def _mostrar_janela_debug(self, frame):
        if not self._mostrar_camera_debug:
            return

        frame_debug = frame.copy()

        for (x_min, y_min, x_max, y_max, cor_rgb) in self._ultimas_amostras_cor:
            cv2.rectangle(frame_debug, (x_min, y_min), (x_max, y_max), (0, 255, 0), 2)

            if cor_rgb is not None:
                cor_bgr = (cor_rgb[2], cor_rgb[1], cor_rgb[0])
                y_topo = max(0, y_min - 20)
                cv2.rectangle(frame_debug, (x_min, y_topo), (x_min + 20, y_min), cor_bgr, -1)
                cv2.rectangle(frame_debug, (x_min, y_topo), (x_min + 20, y_min), (0, 0, 0), 1)

        try:
            cv2.imshow("Teste", frame_debug)
            cv2.waitKey(1)
        except cv2.error as e:
            if not self._erro_janela_debug_reportado:
                self._erro_janela_debug_reportado = True

    def detetar(self):
        if self._detector_desativado and not self._modo_fallback_opencv:
            ok, frame = self._ler_frame_camera()
            if ok:
                frame = cv2.flip(frame, 1)
                self._ultimo_frame = frame
                self._ultimas_amostras_cor = []
                self._mostrar_janela_debug(frame)
            return []

        ok, frame = self._ler_frame_camera()
        if not ok:
            return []

        frame = cv2.flip(frame, 1)
        h_orig, w_orig = frame.shape[:2]

        if w_orig > 640:
            w = 640
            h = int(640 * (h_orig / w_orig))
            frame_analise = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
        else:
            frame_analise = frame
            w, h = w_orig, h_orig

        self._ultimo_frame = frame_analise

        rgb = cv2.cvtColor(frame_analise, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

        resultado = None
        deteccoes = []

        if self._modo_fallback_opencv:
            deteccoes = self._detetar_opencv(frame_analise)
        else:
            try:
                resultado = self._detetar_mediapipe(mp_image)
                self._falhas_detector = 0
                self._erro_detector_reportado = False
            except RuntimeError as e:
                self._falhas_detector += 1

                if not self._erro_detector_reportado:
                    self._erro_detector_reportado = True

                if _erro_incompativel_mediapipe(e):
                    self._ativar_fallback_opencv(str(e))

                    if self._modo_fallback_opencv:
                        self._detector_desativado = False
                        self._falhas_detector = 0
                        deteccoes = self._detetar_opencv(frame_analise)
                    else:
                        self._ultimas_amostras_cor = []
                        self._mostrar_janela_debug(frame_analise)
                        return []

                elif self._running_mode == vision.RunningMode.VIDEO and not self._modo_fallback_ativado:
                    try:
                        self._ativar_fallback_image_mode()
                        resultado = self._detetar_mediapipe(mp_image)
                        self._falhas_detector = 0
                        self._erro_detector_reportado = False
                    except Exception as e2:
                        if _erro_incompativel_mediapipe(e2):
                            self._ativar_fallback_opencv(str(e2))
                            if self._modo_fallback_opencv:
                                self._detector_desativado = False
                                self._falhas_detector = 0
                                deteccoes = self._detetar_opencv(frame_analise)
                            else:
                                self._ultimas_amostras_cor = []
                                self._mostrar_janela_debug(frame_analise)
                                return []
                        else:
                            self._ultimas_amostras_cor = []
                            self._mostrar_janela_debug(frame_analise)
                            return []
                else:
                    if self._falhas_detector >= 30 and not self._modo_fallback_opencv:
                        self._detector_desativado = True
                    self._ultimas_amostras_cor = []
                    self._mostrar_janela_debug(frame_analise)
                    return []
            except Exception as e:
                if not self._erro_detector_reportado:
                    self._erro_detector_reportado = True

                if _erro_incompativel_mediapipe(e):
                    self._ativar_fallback_opencv(str(e))
                    if self._modo_fallback_opencv:
                        self._detector_desativado = False
                        self._falhas_detector = 0
                        deteccoes = self._detetar_opencv(frame_analise)
                    else:
                        self._ultimas_amostras_cor = []
                        self._mostrar_janela_debug(frame_analise)
                        return []
                else:
                    self._ultimas_amostras_cor = []
                    self._mostrar_janela_debug(frame_analise)
                    return []

        if resultado is not None:
            if self._detector_tipo == "pose" and hasattr(resultado, "pose_landmarks"):
                for pose_idx, landmarks in enumerate(resultado.pose_landmarks):
                    torso_indices = [11, 12, 23, 24]
                    visible_torso = [landmarks[idx] for idx in torso_indices if idx < len(landmarks) and landmarks[idx].visibility > 0.4]

                    if visible_torso:
                        x_centro = sum(lm.x for lm in visible_torso) / len(visible_torso)
                    else:
                        visible_all = [lm for lm in landmarks if lm.visibility > 0.25]
                        if visible_all:
                            x_centro = sum(lm.x for lm in visible_all) / len(visible_all)
                        else:
                            x_centro = landmarks[0].x  

                    quadrado = None
                    if len(visible_torso) >= 2:
                        t_x_min = min(lm.x for lm in visible_torso)
                        t_x_max = max(lm.x for lm in visible_torso)
                        t_y_min = min(lm.y for lm in visible_torso)
                        t_y_max = max(lm.y for lm in visible_torso)

                        qx_min = int(max(0, t_x_min * w))
                        qx_max = int(min(w, t_x_max * w))
                        qy_min = int(max(0, t_y_min * h))
                        qy_max = int(min(h, t_y_max * h))

                        largura_torso = qx_max - qx_min
                        altura_torso = qy_max - qy_min

                        if largura_torso > 10 and altura_torso > 10:
                            qx_min = int(qx_min + largura_torso * 0.15)
                            qx_max = int(qx_max - largura_torso * 0.15)
                            qy_min = int(qy_min + altura_torso * 0.15)
                            qy_max = int(qy_max - altura_torso * 0.15)
                            quadrado = (qx_min, qy_min, qx_max, qy_max)

                    if quadrado is None:
                        visible_all = [lm for lm in landmarks if lm.visibility > 0.4]
                        if len(visible_all) >= 4:
                            all_x = [lm.x for lm in visible_all]
                            all_y = [lm.y for lm in visible_all]
                            ax_min, ax_max = min(all_x), max(all_x)
                            ay_min, ay_max = min(all_y), max(all_y)

                            y_mid_min = ay_min + (ay_max - ay_min) * 0.25
                            y_mid_max = ay_min + (ay_max - ay_min) * 0.60

                            qx_min = int(max(0, (ax_min + (ax_max - ax_min) * 0.2) * w))
                            qx_max = int(min(w, (ax_max - (ax_max - ax_min) * 0.2) * w))
                            qy_min = int(max(0, y_mid_min * h))
                            qy_max = int(min(h, y_mid_max * h))

                            if qx_max - qx_min > 5 and qy_max - qy_min > 5:
                                quadrado = (qx_min, qy_min, qx_max, qy_max)

                    cor = None
                    if quadrado is not None:
                        qx_min, qy_min, qx_max, qy_max = quadrado
                        regiao = frame_analise[qy_min:qy_max, qx_min:qx_max]
                        if regiao.size:
                            cor = _cor_predominante(regiao.reshape(-1, 3))

                    all_vis_x = [lm.x * w for lm in landmarks if lm.visibility > 0.3]
                    all_vis_y = [lm.y * h for lm in landmarks if lm.visibility > 0.3]
                    if all_vis_x and all_vis_y:
                        face_bbox = (min(all_vis_x), min(all_vis_y), max(all_vis_x), max(all_vis_y))
                    else:
                        face_bbox = (x_centro * w - 20, 0, x_centro * w + 20, h)

                    score = sum(lm.visibility for lm in landmarks) / len(landmarks) if landmarks else 0.0

                    deteccoes.append({
                        "x": x_centro,
                        "cor": cor,
                        "bbox": quadrado,
                        "face_bbox": face_bbox,
                        "score": score
                    })

            elif self._detector_tipo == "face" and getattr(resultado, "detections", None):
                for detection in resultado.detections:
                    bbox = detection.bounding_box
                    fx_min = bbox.origin_x
                    fy_min = bbox.origin_y
                    fw = bbox.width
                    fh = bbox.height

                    fx_max = min(w, fx_min + fw)
                    fy_max = min(h, fy_min + fh)
                    fx_min = max(0, fx_min)
                    fy_min = max(0, fy_min)
                    fw = max(0, fx_max - fx_min)
                    fh = max(0, fy_max - fy_min)

                    if fw <= 0 or fh <= 0:
                        continue

                    area_face_relativa = float(fw * fh) / float(max(1, w * h))
                    if area_face_relativa < FACE_AREA_MIN_RELATIVA:
                        continue

                    score = 0.0
                    categorias = getattr(detection, "categories", None)
                    if categorias:
                        score = float(categorias[0].score)

                    x_centro = (fx_min + fw / 2) / w

                    cor = None
                    quadrado = _estimar_quadrado_torso(fx_min, fy_min, fw, fh, w, h)
                    if quadrado is not None:
                        qx_min, qy_min, qx_max, qy_max = quadrado
                        regiao = frame_analise[qy_min:qy_max, qx_min:qx_max]
                        cor = _cor_predominante(regiao.reshape(-1, 3))

                    deteccoes.append({
                        "x": x_centro,
                        "cor": cor,
                        "bbox": quadrado,
                        "face_bbox": (fx_min, fy_min, fx_max, fy_max),
                        "score": score,
                    })

        deteccoes = _deduplicar_deteccoes(deteccoes)

        if len(deteccoes) > self._max_pessoas:
            deteccoes = sorted(
                deteccoes,
                key=lambda d: d.get("score", 0.0),
                reverse=True
            )[:self._max_pessoas]
            deteccoes = sorted(deteccoes, key=lambda d: d["x"])

        pares = []
        for t_idx, tracker in enumerate(self._pessoas_rastreadas):
            for d_idx, det in enumerate(deteccoes):
                dist = abs(tracker["x"] - det["x"])
                if dist < 0.12:
                    pares.append((t_idx, d_idx, dist))

        pares.sort(key=lambda x: x[2])

        matched_trackers = set()
        matched_detections = set()
        novas_pessoas_rastreadas = [None] * len(self._pessoas_rastreadas)

        for t_idx, d_idx, dist in pares:
            if t_idx in matched_trackers or d_idx in matched_detections:
                continue

            matched_trackers.add(t_idx)
            matched_detections.add(d_idx)

            tracker = self._pessoas_rastreadas[t_idx]
            det = deteccoes[d_idx]

            cor_suavizada = _suavizar_cor(tracker["cor"], det["cor"])
            x_suavizado = tracker["x"] + (det["x"] - tracker["x"]) * 0.4

            novas_pessoas_rastreadas[t_idx] = {
                "id": tracker["id"],
                "x": x_suavizado,
                "cor": cor_suavizada,
                "frames_missing": 0,
                "frames_vistos": tracker.get("frames_vistos", 1) + 1,
                "bbox": det["bbox"]
            }

        for t_idx, tracker in enumerate(self._pessoas_rastreadas):
            if t_idx not in matched_trackers:
                tracker["frames_missing"] += 1
                if tracker["frames_missing"] < 25:
                    novas_pessoas_rastreadas[t_idx] = tracker

        novas_pessoas_rastreadas = [p for p in novas_pessoas_rastreadas if p is not None]

        for d_idx, det in enumerate(deteccoes):
            if d_idx not in matched_detections:
                novas_pessoas_rastreadas.append({
                    "id": self._proximo_id,
                    "x": det["x"],
                    "cor": det["cor"],
                    "frames_missing": 0,
                    "frames_vistos": 1,
                    "bbox": det["bbox"]
                })
                self._proximo_id += 1

        self._pessoas_rastreadas = novas_pessoas_rastreadas

        pessoas_retorno = []
        amostras_debug = []
        for p in self._pessoas_rastreadas:
            if (
                p["frames_missing"] < 12
                and p.get("frames_vistos", 1) >= FRAMES_CONFIRMACAO_PESSOA
            ):
                pessoas_retorno.append(Pessoa(p["id"], p["x"], p["cor"]))
                if p["bbox"] is not None:
                    qx_min, qy_min, qx_max, qy_max = p["bbox"]
                    amostras_debug.append((qx_min, qy_min, qx_max, qy_max, p["cor"]))

        self._ultimas_amostras_cor = amostras_debug
        self._mostrar_janela_debug(frame_analise)

        return sorted(pessoas_retorno, key=lambda p: p.x)

    def cor_dos_torsos(self):
        if self._ultimo_frame is None or not self._ultimas_amostras_cor:
            return None

        regioes = []
        for (x_min, y_min, x_max, y_max, _) in self._ultimas_amostras_cor:
            regiao = self._ultimo_frame[y_min:y_max, x_min:x_max]
            if regiao.size:
                regioes.append(regiao.reshape(-1, 3))

        if not regioes:
            return None

        return _cor_predominante(np.concatenate(regioes, axis=0))

    def fechar(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None

        if self._mostrar_camera_debug:
            try:
                cv2.destroyWindow("Teste")
            except cv2.error:
                pass
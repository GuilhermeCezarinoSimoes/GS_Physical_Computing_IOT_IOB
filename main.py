"""
NEXUS Guard - IoB Fatigue Monitor
Sistema de monitoramento de fadiga para operadores em bases extremas.

=======================================================================
PIPELINE GERAL DO SISTEMA
=======================================================================

  [WEBCAM]
      |
      v
  [PRE-PROCESSAMENTO] - OpenCV
      | espelha o frame + converte BGR para RGB
      v
  [DETECCAO FACIAL] - MediaPipe FaceMesh
      | detecta 478 pontos do rosto em tempo real
      v
  [EXTRACAO DOS OLHOS]
      | captura 6 pontos de cada olho (esquerdo e direito)
      v
  [CALCULO EAR] - Eye Aspect Ratio
      | mede se o olho esta aberto ou fechado pela geometria dos pontos
      v
  [LOGICA DE FADIGA]
      | EAR >= 0.22 --> STATUS: NOMINAL  (olho aberto)
      | EAR <  0.22 por >= 2.5s --> CRITICAL ALERT (operador caiu)
      v
  [ALERTA + PAYLOAD MQTT]
      | desenha alerta vermelho na tela
      | imprime JSON de emergencia no console

=======================================================================
ESTADOS DO OPERADOR
=======================================================================

  NOMINAL (borda verde)
      | olhos fecham (EAR < 0.22)
      v
  WARNING (borda laranja) - tempo ainda < 2.5s
      | olhos permanecem fechados
      v
  CRITICAL (borda vermelha) - tempo >= 2.5s
      | --> dispara payload MQTT para o painel do NEXUS

=======================================================================
"""

import cv2
import mediapipe as mp
import numpy as np
import json
import time
from datetime import datetime, timezone

# -----------------------------------------------------------------------
# CONFIGURACOES
# -----------------------------------------------------------------------

# Indices dos 6 landmarks de cada olho no MediaPipe FaceMesh
LEFT_EYE  = [362, 385, 387, 263, 373, 380]
RIGHT_EYE = [33,  160, 158, 133, 153, 144]

EAR_THRESHOLD  = 0.22  # abaixo disso o olho e considerado fechado
CLOSED_SECONDS = 2.5   # segundos fechado para disparar o alerta
ALERT_COOLDOWN = 5.0   # intervalo minimo entre alertas consecutivos

OPERATOR_ID = "OP-001"
BASE_ID     = "NEXUS-ANTARCTICA-01"

# -----------------------------------------------------------------------
# CORES DO HUD (BGR)
# -----------------------------------------------------------------------

COLOR_OK       = (0, 220, 100)   # verde - status normal
COLOR_WARNING  = (0, 180, 255)   # laranja - olho fechando
COLOR_CRITICAL = (0, 50, 230)    # vermelho - alerta critico
COLOR_BG       = (15, 15, 15)
COLOR_WHITE    = (230, 230, 230)
COLOR_ACCENT   = (255, 200, 0)   # amarelo - titulo


# -----------------------------------------------------------------------
# FUNCAO: calcula o Eye Aspect Ratio (EAR)
# -----------------------------------------------------------------------
# Como funciona:
#   Pega 6 pontos ao redor do olho e calcula a proporcao
#   entre a altura e a largura do olho.
#
#        p2   p3
#   p1 ----------- p4   <- horizontal
#        p6   p5
#
#   EAR = (||p2-p6|| + ||p3-p5||) / (2 * ||p1-p4||)
#
#   Olho aberto  --> EAR ~ 0.25 a 0.35
#   Olho fechado --> EAR ~ 0.00 a 0.15
# -----------------------------------------------------------------------
def ear(landmarks, eye_indices, img_w, img_h):
    pts = []
    for idx in eye_indices:
        lm = landmarks[idx]
        pts.append(np.array([lm.x * img_w, lm.y * img_h]))

    v1 = np.linalg.norm(pts[1] - pts[5])  # distancia vertical 1
    v2 = np.linalg.norm(pts[2] - pts[4])  # distancia vertical 2
    h  = np.linalg.norm(pts[0] - pts[3])  # distancia horizontal

    return (v1 + v2) / (2.0 * h + 1e-6)


# -----------------------------------------------------------------------
# FUNCAO: desenha barra de progresso estilo HUD
# -----------------------------------------------------------------------
def draw_hud_bar(frame, x, y, w, h, label, value, max_val, color):
    cv2.rectangle(frame, (x, y), (x + w, y + h), (50, 50, 50), -1)
    fill = int(w * min(value / max_val, 1.0))
    cv2.rectangle(frame, (x, y), (x + fill, y + h), color, -1)
    cv2.rectangle(frame, (x, y), (x + w, y + h), color, 1)
    cv2.putText(frame, f"{label}: {value:.2f}", (x + 4, y + h - 4),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, COLOR_WHITE, 1, cv2.LINE_AA)


# -----------------------------------------------------------------------
# FUNCAO: desenha os pontos e contorno do olho no frame
# -----------------------------------------------------------------------
def draw_eye_landmarks(frame, landmarks, eye_indices, img_w, img_h, color):
    pts = []
    for idx in eye_indices:
        lm = landmarks[idx]
        px = int(lm.x * img_w)
        py = int(lm.y * img_h)
        pts.append((px, py))
        cv2.circle(frame, (px, py), 2, color, -1)
    for i in range(len(pts)):
        cv2.line(frame, pts[i], pts[(i + 1) % len(pts)], color, 1, cv2.LINE_AA)


# -----------------------------------------------------------------------
# FUNCAO: monta o payload JSON que seria enviado via MQTT
# -----------------------------------------------------------------------
# Este JSON simularia a mensagem publicada no broker central do NEXUS,
# ativando o protocolo de emergencia no painel de controle da base.
# -----------------------------------------------------------------------
def build_mqtt_payload(status, ear_avg, elapsed):
    return {
        "system":    "NEXUS Guard",
        "module":    "IoB Fatigue Monitor",
        "base_id":   BASE_ID,
        "operator":  OPERATOR_ID,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "alert": {
            "type":                status,
            "ear_avg":             round(ear_avg, 4),
            "eyes_closed_seconds": round(elapsed, 2),
            "severity":            "CRITICAL" if status == "OPERATOR_DOWN" else "WARNING",
            "action_required":     "DISPATCH_EMERGENCY_TEAM" if status == "OPERATOR_DOWN" else "MONITOR"
        },
        "mqtt_topic": f"nexus/{BASE_ID}/iob/fatigue"
    }


# -----------------------------------------------------------------------
# FUNCAO: renderiza o HUD completo sobre o frame
# -----------------------------------------------------------------------
def draw_overlay(frame, status, ear_avg, elapsed, alert_active):
    h, w = frame.shape[:2]

    # faixa superior com titulo e relogio
    cv2.rectangle(frame, (0, 0), (w, 50), (20, 20, 20), -1)
    cv2.putText(frame, "[ NEXUS GUARD ]  IoB Fatigue Monitor",
                (10, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.7, COLOR_ACCENT, 2, cv2.LINE_AA)
    ts = datetime.now().strftime("%Y-%m-%d  %H:%M:%S")
    cv2.putText(frame, ts, (w - 220, 32),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, COLOR_WHITE, 1, cv2.LINE_AA)

    # painel lateral com informacoes do operador e barras de status
    panel_w = 230
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 55), (panel_w, 220), (20, 20, 20), -1)
    cv2.addWeighted(overlay, 0.6, frame, 0.4, 0, frame)

    cv2.putText(frame, f"BASE : {BASE_ID}", (8, 75),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, COLOR_WHITE, 1, cv2.LINE_AA)
    cv2.putText(frame, f"OP   : {OPERATOR_ID}", (8, 93),
                cv2.FONT_HERSHEY_SIMPLEX, 0.4, COLOR_WHITE, 1, cv2.LINE_AA)

    # barra mostrando o valor atual do EAR
    ear_color = COLOR_CRITICAL if ear_avg < EAR_THRESHOLD else COLOR_OK
    draw_hud_bar(frame, 8, 108, panel_w - 16, 18, "EAR", ear_avg, 0.40, ear_color)

    # barra mostrando o tempo com olhos fechados
    t_color = COLOR_CRITICAL if elapsed >= CLOSED_SECONDS else COLOR_WARNING
    draw_hud_bar(frame, 8, 135, panel_w - 16, 18, "Closed(s)", elapsed, CLOSED_SECONDS, t_color)

    # texto de status geral
    status_color = COLOR_CRITICAL if alert_active else COLOR_OK
    status_label = "CRITICAL" if alert_active else "NOMINAL"
    cv2.putText(frame, f"STATUS: {status_label}", (8, 175),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, status_color, 2, cv2.LINE_AA)
    cv2.putText(frame, f"THRESH: EAR < {EAR_THRESHOLD}  |  {CLOSED_SECONDS}s", (8, 200),
                cv2.FONT_HERSHEY_SIMPLEX, 0.38, (150, 150, 150), 1, cv2.LINE_AA)

    # banner de alerta critico no centro da tela (pisca a cada 0.5s)
    if alert_active:
        overlay2 = frame.copy()
        cv2.rectangle(overlay2, (0, h // 2 - 60), (w, h // 2 + 60), (0, 0, 180), -1)
        cv2.addWeighted(overlay2, 0.55, frame, 0.45, 0, frame)

        if int(time.time() * 2) % 2 == 0:
            text1 = "!! CRITICAL ALERT: OPERATOR DOWN !!"
            text2 = "EMERGENCY PROTOCOL ACTIVATED"
            t1_sz = cv2.getTextSize(text1, cv2.FONT_HERSHEY_DUPLEX, 0.9, 2)[0]
            t2_sz = cv2.getTextSize(text2, cv2.FONT_HERSHEY_DUPLEX, 0.6, 1)[0]
            cv2.putText(frame, text1, ((w - t1_sz[0]) // 2, h // 2 - 10),
                        cv2.FONT_HERSHEY_DUPLEX, 0.9, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(frame, text2, ((w - t2_sz[0]) // 2, h // 2 + 35),
                        cv2.FONT_HERSHEY_DUPLEX, 0.6, COLOR_ACCENT, 1, cv2.LINE_AA)

    # borda colorida indica o estado do operador
    border_color = COLOR_CRITICAL if alert_active else COLOR_OK
    cv2.rectangle(frame, (0, 0), (w - 1, h - 1), border_color, 3)


# -----------------------------------------------------------------------
# FUNCAO PRINCIPAL - loop do pipeline
# -----------------------------------------------------------------------
def main():
    print("=" * 60)
    print("  NEXUS Guard - IoB Fatigue Monitor")
    print(f"  Base    : {BASE_ID}")
    print(f"  Operador: {OPERATOR_ID}")
    print("  Pressione [Q] para encerrar.")
    print("=" * 60)

    # -----------------------------------------------------------------------
    # ETAPA 1 - inicializa o MediaPipe FaceMesh
    # Usa 478 landmarks com refinamento de iris para maior precisao nos olhos
    # -----------------------------------------------------------------------
    mp_face_mesh = mp.solutions.face_mesh
    face_mesh = mp_face_mesh.FaceMesh(
        max_num_faces=1,
        refine_landmarks=True,
        min_detection_confidence=0.6,
        min_tracking_confidence=0.6
    )

    # -----------------------------------------------------------------------
    # ETAPA 2 - abre a webcam
    # -----------------------------------------------------------------------
    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_FPS, 30)

    if not cap.isOpened():
        print("[ERRO] Nao foi possivel acessar a webcam.")
        return

    # variaveis de controle de estado
    eyes_closed_start = None  # momento em que os olhos fecharam
    alert_active      = False
    last_alert_time   = 0.0
    elapsed_closed    = 0.0

    # -----------------------------------------------------------------------
    # ETAPA 3 - loop principal: le frame a frame da webcam
    # -----------------------------------------------------------------------
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame = cv2.flip(frame, 1)  # espelha para parecer mais natural
        h, w = frame.shape[:2]

        # -----------------------------------------------------------------------
        # ETAPA 4 - converte e processa com o MediaPipe
        # -----------------------------------------------------------------------
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        results = face_mesh.process(rgb)
        rgb.flags.writeable = True

        ear_avg = 0.35  # valor padrao (olho aberto) caso nenhum rosto seja detectado

        if results.multi_face_landmarks:
            landmarks = results.multi_face_landmarks[0].landmark

            # -----------------------------------------------------------------------
            # ETAPA 5 - calcula o EAR dos dois olhos e tira a media
            # -----------------------------------------------------------------------
            ear_left  = ear(landmarks, LEFT_EYE,  w, h)
            ear_right = ear(landmarks, RIGHT_EYE, w, h)
            ear_avg   = (ear_left + ear_right) / 2.0

            # destaca os pontos dos olhos no frame
            eye_color = COLOR_CRITICAL if ear_avg < EAR_THRESHOLD else COLOR_OK
            draw_eye_landmarks(frame, landmarks, LEFT_EYE,  w, h, eye_color)
            draw_eye_landmarks(frame, landmarks, RIGHT_EYE, w, h, eye_color)

            # -----------------------------------------------------------------------
            # ETAPA 6 - logica de deteccao de fadiga com temporizador
            # -----------------------------------------------------------------------
            now = time.time()
            if ear_avg < EAR_THRESHOLD:
                # inicia o temporizador na primeira vez que o olho fecha
                if eyes_closed_start is None:
                    eyes_closed_start = now
                elapsed_closed = now - eyes_closed_start
            else:
                # olho abriu: reseta tudo
                eyes_closed_start = None
                elapsed_closed    = 0.0
                alert_active      = False

            # -----------------------------------------------------------------------
            # ETAPA 7 - dispara o alerta se passou do limite de tempo
            # -----------------------------------------------------------------------
            if elapsed_closed >= CLOSED_SECONDS:
                alert_active = True
                if now - last_alert_time > ALERT_COOLDOWN:
                    last_alert_time = now
                    payload = build_mqtt_payload("OPERATOR_DOWN", ear_avg, elapsed_closed)
                    print("\n[NEXUS GUARD] *** ALERTA CRITICO ***")
                    print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            # sem rosto detectado: reseta o temporizador
            eyes_closed_start = None
            elapsed_closed    = 0.0

        # -----------------------------------------------------------------------
        # ETAPA 8 - renderiza o HUD e exibe o frame
        # -----------------------------------------------------------------------
        draw_overlay(frame, "OPERATOR_DOWN" if alert_active else "NOMINAL",
                     ear_avg, elapsed_closed, alert_active)

        cv2.imshow("NEXUS Guard - IoB Fatigue Monitor", frame)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    # libera os recursos ao encerrar
    cap.release()
    cv2.destroyAllWindows()
    face_mesh.close()
    print("[NEXUS Guard] Monitoramento encerrado.")


if __name__ == "__main__":
    main()

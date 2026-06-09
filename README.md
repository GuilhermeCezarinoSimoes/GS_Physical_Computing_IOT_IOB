# NEXUS Guard — IoB Fatigue Monitor

> **Global Solution FIAP 2026 · Physical Computing: IoT & IoB**
> Disciplina: Physical Computing — IoT & IoB

---

## Demonstração em Vídeo

[![NEXUS Guard - Demonstração](https://img.shields.io/badge/YouTube-Assistir%20Demo-red?logo=youtube)](https://youtu.be/rBBK07hoVzU?si=6wrWmE2MAyfO70pQ)

> Substitua o link acima pelo link do vídeo no YouTube após a gravação.

---

## Descrição da Solução

O **NEXUS Guard** é o módulo de **Internet of Bodies (IoB)** do ecossistema **NEXUS** — sistema operacional desenvolvido para gerenciar bases de operação em ambientes extremos (Antártida, plataformas offshore, bases espaciais e militares).

Em cenários de isolamento severo, operadores enfrentam privação de sono, hipotermia e sobrecarga cognitiva. O NEXUS Guard monitora em tempo real o estado de alerta do operador por meio de **Visão Computacional**, detectando sinais precoces de fadiga ou incapacitação.

---

## Pipeline de Visão Computacional

```
Webcam (30fps)
    |
    v
MediaPipe FaceMesh (478 pontos)
    |
    v
Extração dos pontos dos olhos (LEFT_EYE / RIGHT_EYE)
    |
    v
Cálculo do EAR — Eye Aspect Ratio
EAR = (||p2-p6|| + ||p3-p5||) / (2 x ||p1-p4||)
    |
    |-- EAR >= 0.22  -->  STATUS: NOMINAL
    |
    +-- EAR <  0.22 por >= 2.5s  -->  ALERTA CRÍTICO: OPERATOR DOWN
                                       Payload JSON --> (MQTT: nexus/{base}/iob/fatigue)
```

---

## Conexão com o Ecossistema NEXUS e a Indústria Espacial

Na Indústria Espacial, fadiga e perda de consciência em ambientes isolados representam riscos fatais. A NASA e a ESA já utilizam sistemas de monitoramento biométrico passivo em astronautas. O NEXUS Guard implementa esse conceito via câmera padrão — sem sensores invasivos — alinhando-se às tendências de **IoB para missões de longa duração** (Lua, Marte, Antártida).

O payload JSON gerado simula uma mensagem que seria publicada via **MQTT** no broker central do NEXUS, disparando protocolos de emergência no painel de controle da base.

---

## Bibliotecas Utilizadas

| Biblioteca | Versão | Função |
|---|---|---|
| `opencv-python` | 4.10.0.84 | Captura de vídeo, renderização do HUD |
| `mediapipe` | 0.10.14 | FaceMesh — detecção de 478 landmarks faciais |
| `numpy` | 1.26.4 | Cálculo vetorial do EAR |

---

## Instalação e Execução

### Pré-requisitos

- Python **3.10 – 3.12** (recomendado: 3.11)
- Webcam funcional
- Sistema operacional: Windows / Linux / macOS

### Passo a Passo

```bash
# 1. Clone o repositório
git clone https://github.com/GuilhermeCezarinoSimoes/GS_Physical_Computing_IOT_IOB.git
cd GS_Physical_Computing_IOT_IOB

# 2. Crie e ative um ambiente virtual (recomendado)
python -m venv venv

# Windows
venv\Scripts\activate

# Linux / macOS
source venv/bin/activate

# 3. Instale as dependências
pip install -r requirements.txt

# 4. Execute o sistema
python main.py
```

### Controles

| Tecla | Ação |
|---|---|
| `Q` | Encerrar o monitoramento |

---

## Comportamento Esperado

- A janela exibe o feed da webcam com **HUD estilo cockpit** (barra de EAR, timer de olhos internos, status do operador).
- Enquanto os olhos estiverem abertos (EAR ≥ 0.22): borda **verde** + status `NOMINAL`.
- Ao fechar os olhos por mais de **2,5 segundos**: borda **vermelha** + banner `CRITICAL ALERT: OPERATOR DOWN` piscante + payload JSON impresso no console.

### Exemplo de Payload MQTT

```json
{
  "system": "NEXUS Guard",
  "module": "IoB Fatigue Monitor",
  "base_id": "NEXUS-ANTARCTICA-01",
  "operator": "OP-001",
  "timestamp": "2026-06-02T14:32:11.843Z",
  "alert": {
    "type": "OPERATOR_DOWN",
    "ear_avg": 0.0812,
    "eyes_closed_seconds": 2.51,
    "severity": "CRITICAL",
    "action_required": "DISPATCH_EMERGENCY_TEAM"
  },
  "mqtt_topic": "nexus/NEXUS-ANTARCTICA-01/iob/fatigue"
}
```

---

## Integrantes

| Nome | RM |
|---|---|
| Fabrini Araujo | 557813 |
| Guilherme Cezarino Simoes | 557724 |
| Rodrigo Leme | 550266 |

---

## Licença

Projeto acadêmico — FIAP 2026. Todos os direitos reservados ao Squad NEXUS.

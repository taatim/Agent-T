# 🤖 Agent T: The Autonomous Negotiation & Operations Voice Agent

![Agent T Banner](https://img.shields.io/badge/Status-Active_Development-success?style=for-the-badge&logo=github)
![Python Version](https://img.shields.io/badge/Python-3.10+-blue?style=for-the-badge&logo=python)
![Azure ACS](https://img.shields.io/badge/Powered%20By-Azure%20ACS-0078D4?style=for-the-badge&logo=microsoftazure)
![License](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)

> **"The voice agent that doesn't just talk—it negotiates, protects data, and gets the job done."**

**Agent T** is a next-generation programmable voice agent designed for high-stakes, varying-latency environments. Built on top of **Azure Communication Services (ACS)** and advanced LLMs, Agent T solves the "awkward pause" problem of traditional voicebots while adding a layer of **security-first PII handling**.

Whether you're booking appointments, negotiating service windows, or handling sensitive customer data, Agent T provides a human-like, interruptible, and intelligent voice interface.

---

## 🌟 Key Features

### 🧠 **Intelligent Conversation State Machine**
Agent T isn't just a chatbot with a TTS engine. It uses a robust `NegotiatorState` logic to handle complex flows:
- **Intelligent Listening**: Detects when to speak and when to listen, reducing "talking over" users.
- **Smart Interruptions**: Fully interruptible at any time ("Always On" listening).
- **Hold Music Detection**: Patiently waits on hold and resumes immediately when a human returns.
- **Voicemail Detection**: Automatically leaves a concise, pre-defined message if a machine picks up.

### 🛡️ **PII Trap™ Security Architecture**
**Stop sending credit card numbers to LLMs.**
Agent T introduces the **PII Trap**—a unique architectural pattern that intercepts sensitive data *before* it hits the logic layer.
- **Latency Masking**: Agent T uses filler phrases ("One moment while I protect that...") to mask the latency of secure processing.
- **Human-in-the-Loop Injection**: Securely injects sensitive data (like CVV codes or IDs) purely into the audio stream without logging it to the LLM history.

### ⚡ **Low-Latency Performance**
- **Optimized for Azure**: Native integration with ACS for crystal-clear wideband audio.
- **Async & Event-Driven**: Built on Python `asyncio` and WebSockets for real-time responsiveness.

---

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- An Azure Communication Services resource
- An Azure OpenAI or OpenAI API Key
- `cloudflared` or `ngrok` (for tunneling to receive Azure callbacks)

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/agentT.git
   cd agentT
   ```

2. **Set up environment variables**
   ```bash
   cp env.example .env
   # Edit .env with your Azure & OpenAI credentials
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the Application**
   ```bash
   ./run_app_docker.sh
   ```

5. **Start Tunnel** (for Azure Callbacks)
   
   **Option A: Cloudflare Tunnel (Free, Recommended)**
   ```bash
   # Install cloudflared
   brew install cloudflare/cloudflare/cloudflared  # macOS
   
   # Start tunnel
   ./start_tunnel.sh
   ```
   Copy the generated URL and update `CALLBACK_URI_HOST` in your `.env`.

   **Option B: ngrok**
   ```bash
   ngrok http 8000
   ```

---

## 🛠️ Architecture Overview

The system is composed of three main actors:
1. **The Orchestrator (`app.py`)**: A Flask + WebSocket server that manages call life-cycles.
2. **The Negotiator (`negotiator.py`)**: The complex state machine driving the conversation strategy.
3. **The Voice Brain (`agent_logic.py`)**: The core LLM processing unit that generates natural responses.

```mermaid
graph TD
    A[Public PSTN] -->|Call| B(Azure ACS)
    B -->|WebHooks| C{Agent T Server}
    C -->|Events| D[Negotiator State Machine]
    D -->|Context| E[LLM Brain]
    D -->|PII Check| F[PII Trap]
    E -->|Response| B
    F -->|Secure Audio| B
```

---

## 🧪 Testing

We include a robust suite of tools to test your agent without burning credits.

**Live Dial Test:**
```bash
python live_test_dial.py
```
*Initiates a real call to your target number to test the full loop.*

---

## 🤝 Contributing

We welcome contributions! Please check out the [Issues](https://github.com/yourusername/agentT/issues) page.

1. Fork the Project
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`)
3. Commit your Changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the Branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

---

## 📄 License

Distributed under the MIT License. See `LICENSE` for more information.

---

<center>
built with ❤️ by the Agent T Team
</center>

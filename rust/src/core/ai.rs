//! Assistente de IA local via Ollama (/api/chat), numa thread.
use crossbeam_channel::Sender;
use serde_json::json;

#[derive(Clone, Debug)]
pub struct Msg {
    pub role: String,
    pub content: String,
}

pub const SYSTEM: &str = "Você é o assistente da Alpha IDE, uma IDE para microcontroladores (PIC18F4550 com XC8, Raspberry Pi Pico com MicroPython, ESP32 e Arduino UNO R4). Responda em português do Brasil, de forma curta e prática. Quando mostrar código, use blocos ``` com a linguagem.";

/// Manda a conversa ao Ollama e devolve a resposta (ou erro) pelo canal.
pub fn chat(url: String, model: String, history: Vec<Msg>, context: String, tx: Sender<Result<String, String>>) {
    std::thread::spawn(move || {
        let mut msgs = vec![json!({"role": "system", "content": SYSTEM})];
        if !context.is_empty() {
            msgs.push(json!({"role": "system", "content": format!("Arquivo aberto no editor:\n```\n{context}\n```")}));
        }
        for m in history {
            msgs.push(json!({"role": m.role, "content": m.content}));
        }
        let body = json!({"model": model, "messages": msgs, "stream": false});
        let res = ureq::post(format!("{}/api/chat", url.trim_end_matches('/')))
            .send_json(&body)
            .map_err(|e| format!("Ollama não respondeu em {url}: {e}. Ele está aberto (ollama serve) com o modelo {model}?"))
            .and_then(|mut r| r.body_mut().read_json::<serde_json::Value>().map_err(|e| e.to_string()))
            .map(|v| v["message"]["content"].as_str().unwrap_or("").to_string());
        let _ = tx.send(res);
    });
}

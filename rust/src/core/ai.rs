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
pub fn chat(
    url: String,
    model: String,
    history: Vec<Msg>,
    context: String,
    tx: Sender<Result<String, String>>,
) {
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

/// Lista os modelos instalados no Ollama (botão "Verificar conexão com Ollama").
pub fn list_models(url: String, tx: Sender<Result<Vec<String>, String>>) {
    std::thread::spawn(move || {
        let res = ureq::get(format!("{}/api/tags", url.trim_end_matches('/')))
            .call()
            .map_err(|e| format!("Ollama não respondeu em {url}: {e}"))
            .and_then(|mut r| {
                r.body_mut()
                    .read_json::<serde_json::Value>()
                    .map_err(|e| e.to_string())
            })
            .map(|v| {
                v["models"]
                    .as_array()
                    .map(|a| {
                        a.iter()
                            .filter_map(|m| m["name"].as_str().map(String::from))
                            .collect()
                    })
                    .unwrap_or_default()
            });
        let _ = tx.send(res);
    });
}

/// Sugestão enquanto digita (FIM, como a versão PyQt6): o modelo completa o meio entre o
/// texto antes e depois do cursor. Devolve só o trecho novo, limpo.
pub fn complete(
    url: String,
    model: String,
    prefix: String,
    suffix: String,
    tx: Sender<(u64, Result<String, String>)>,
    seq: u64,
) {
    std::thread::spawn(move || {
        let prompt = format!("<|fim_prefix|>{prefix}<|fim_suffix|>{suffix}<|fim_middle|>");
        let body = json!({
            "model": model,
            "prompt": prompt,
            "raw": true,
            "stream": false,
            "options": {"num_predict": 128, "temperature": 0, "stop": ["<|fim_prefix|>", "<|fim_suffix|>", "<|fim_middle|>", "<|endoftext|>", "\n\n\n"]}
        });
        let res = ureq::post(format!("{}/api/generate", url.trim_end_matches('/')))
            .send_json(&body)
            .map_err(|e| e.to_string())
            .and_then(|mut r| {
                r.body_mut()
                    .read_json::<serde_json::Value>()
                    .map_err(|e| e.to_string())
            })
            .map(|v| clean_suggestion(v["response"].as_str().unwrap_or("")));
        let _ = tx.send((seq, res));
    });
}

/// Tira marcas do modelo e cerca de código, e limita o tamanho (2000 caracteres).
pub fn clean_suggestion(s: &str) -> String {
    let mut t = s.to_string();
    for tok in [
        "<|fim_prefix|>",
        "<|fim_suffix|>",
        "<|fim_middle|>",
        "<|endoftext|>",
        "<|file_sep|>",
    ] {
        t = t.replace(tok, "");
    }
    if t.trim_start().starts_with("```") {
        t = code_blocks(&t).into_iter().next().unwrap_or_default();
    }
    let t = t.trim_end().to_string();
    t.chars().take(2000).collect()
}

/// Blocos ``` de uma resposta, sem a linha da linguagem (como code_blocks() do PyQt6).
pub fn code_blocks(text: &str) -> Vec<String> {
    let mut out = vec![];
    let mut rest = text;
    while let Some(a) = rest.find("```") {
        let after = &rest[a + 3..];
        let Some(nl) = after.find('\n') else { break };
        let body = &after[nl + 1..];
        let Some(end) = body.find("```") else { break };
        out.push(body[..end].trim_end_matches('\n').to_string());
        rest = &body[end + 3..];
    }
    out
}

#[cfg(test)]
mod tests {
    #[test]
    fn blocos_de_codigo() {
        let t = "Veja:\n```c\nint x;\n```\ne\n```\nprint(1)\n```";
        assert_eq!(
            super::code_blocks(t),
            vec!["int x;".to_string(), "print(1)".to_string()]
        );
    }

    #[test]
    fn sugestao_limpa() {
        assert_eq!(
            super::clean_suggestion("    led.on()<|endoftext|>\n"),
            "    led.on()"
        );
        assert_eq!(super::clean_suggestion("```python\nx = 1\n```"), "x = 1");
    }
}

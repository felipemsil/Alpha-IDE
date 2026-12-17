//! Realce de sintaxe rápido (um passe só, sem regex) para Python, C/Arduino e Verilog.
//! Gera um `LayoutJob` do egui; a interface guarda o resultado em cache.
use super::theme::*;
use eframe::egui::{Color32, FontId, TextFormat, text::LayoutJob};

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub enum Syntax {
    Python,
    C,
    Verilog,
    Plain,
}

impl Syntax {
    pub fn for_path(p: &std::path::Path) -> Syntax {
        match p.extension().map(|e| e.to_string_lossy().to_ascii_lowercase()).as_deref() {
            Some("py") => Syntax::Python,
            Some("c" | "h" | "cpp" | "hpp" | "ino") => Syntax::C,
            Some("v" | "sv") => Syntax::Verilog,
            _ => Syntax::Plain,
        }
    }
}

const PY_KW: &[&str] = &[
    "False", "None", "True", "and", "as", "assert", "async", "await", "break", "class", "continue", "def", "del", "elif",
    "else", "except", "finally", "for", "from", "global", "if", "import", "in", "is", "lambda", "nonlocal", "not", "or",
    "pass", "raise", "return", "try", "while", "with", "yield",
];
const PY_BUILTINS: &[&str] = &[
    "print", "len", "range", "type", "int", "str", "float", "list", "dict", "tuple", "set", "bool", "open", "input",
    "enumerate", "zip", "map", "filter", "sorted", "reversed", "max", "min", "sum", "abs", "round", "isinstance",
    "hasattr", "getattr", "setattr", "super", "repr", "hex", "bin", "oct", "chr", "ord", "format", "iter", "next", "any",
    "all", "bytes", "bytearray", "Exception", "ValueError", "TypeError", "RuntimeError", "OSError", "KeyboardInterrupt",
];
const PY_GPIO: &[&str] = &[
    "GPIO", "machine", "Pin", "PWM", "ADC", "I2C", "SPI", "UART", "Timer", "OUT", "IN", "HIGH", "LOW", "PULL_UP",
    "PULL_DOWN", "IRQ_RISING", "IRQ_FALLING", "time", "sleep", "sleep_ms", "utime", "network", "neopixel",
];
const C_KW: &[&str] = &[
    "if", "else", "while", "for", "do", "return", "static", "inline", "volatile", "const", "struct", "typedef", "enum",
    "union", "switch", "case", "default", "break", "continue", "extern", "sizeof", "goto", "true", "false", "NULL",
];
const C_TYPES: &[&str] = &[
    "int", "void", "char", "float", "double", "long", "short", "unsigned", "signed", "bool", "size_t", "uint8_t",
    "uint16_t", "uint32_t", "uint64_t", "int8_t", "int16_t", "int32_t", "int64_t", "byte", "String", "boolean",
];
const C_GPIO: &[&str] = &[
    "pinMode", "digitalWrite", "digitalRead", "delay", "delayMicroseconds", "analogRead", "analogWrite", "HIGH", "LOW",
    "OUTPUT", "INPUT", "INPUT_PULLUP", "Serial", "__delay_ms", "__delay_us", "LED_BUILTIN",
];
const V_KW: &[&str] = &[
    "module", "endmodule", "input", "output", "inout", "wire", "reg", "logic", "always", "always_ff", "always_comb",
    "begin", "end", "assign", "posedge", "negedge", "or", "and", "not", "if", "else", "case", "casez", "endcase",
    "default", "localparam", "parameter", "integer", "genvar", "generate", "endgenerate", "for", "function",
    "endfunction", "initial",
];

fn is_ident_start(c: char) -> bool {
    c.is_alphabetic() || c == '_'
}
fn is_ident(c: char) -> bool {
    c.is_alphanumeric() || c == '_'
}

pub fn layout(text: &str, syntax: Syntax, font: FontId) -> LayoutJob {
    let mut job = LayoutJob::default();
    let fmt = |c: Color32, italic: bool| TextFormat { font_id: font.clone(), color: c, italics: italic, ..Default::default() };
    let push = |job: &mut LayoutJob, s: &str, c: Color32, italic: bool| {
        if !s.is_empty() {
            job.append(s, 0.0, fmt(c, italic));
        }
    };
    if syntax == Syntax::Plain {
        push(&mut job, text, TEXT_MAIN, false);
        return job;
    }
    let chars: Vec<(usize, char)> = text.char_indices().collect();
    let n = chars.len();
    let at = |i: usize| if i < n { chars[i].1 } else { '\0' };
    let off = |i: usize| if i < n { chars[i].0 } else { text.len() };
    let mut i = 0;
    let mut line_start = true; // só espaços desde o início da linha
    let mut after_def = false; // Python: nome depois de def/class
    let mut in_include = false; // C: depois de #include
    while i < n {
        let c = at(i);
        let start = i;
        // Comentários
        let line_cmt = match syntax {
            Syntax::Python => c == '#',
            _ => c == '/' && at(i + 1) == '/',
        };
        if line_cmt {
            while i < n && at(i) != '\n' {
                i += 1;
            }
            push(&mut job, &text[off(start)..off(i)], SYN_CMT, true);
            continue;
        }
        if syntax != Syntax::Python && c == '/' && at(i + 1) == '*' {
            i += 2;
            while i < n && !(at(i) == '*' && at(i + 1) == '/') {
                i += 1;
            }
            i = (i + 2).min(n);
            push(&mut job, &text[off(start)..off(i)], SYN_CMT, true);
            continue;
        }
        // Strings
        if c == '"' || c == '\'' || (syntax == Syntax::C && in_include && c == '<') {
            let close = if c == '<' { '>' } else { c };
            let triple = syntax == Syntax::Python && at(i + 1) == c && at(i + 2) == c && c != '<';
            if triple {
                i += 3;
                while i < n && !(at(i) == c && at(i + 1) == c && at(i + 2) == c) {
                    if at(i) == '\\' {
                        i += 1;
                    }
                    i += 1;
                }
                i = (i + 3).min(n);
            } else if syntax == Syntax::Verilog && c == '\'' {
                // 24'd13 é número; um ' solto não abre string em Verilog
                i += 1;
                while i < n && is_ident(at(i)) {
                    i += 1;
                }
                push(&mut job, &text[off(start)..off(i)], SYN_NUM, false);
                line_start = false;
                continue;
            } else {
                i += 1;
                while i < n && at(i) != close && at(i) != '\n' {
                    if at(i) == '\\' {
                        i += 1;
                    }
                    i += 1;
                }
                if at(i) == close {
                    i += 1;
                }
            }
            push(&mut job, &text[off(start)..off(i.min(n))], SYN_STR, false);
            in_include = false;
            line_start = false;
            continue;
        }
        // Pré-processador C / diretivas
        if syntax != Syntax::Python && c == '#' && line_start {
            i += 1;
            while i < n && (at(i) == ' ' || at(i) == '\t') {
                i += 1;
            }
            while i < n && is_ident(at(i)) {
                i += 1;
            }
            let word = text[off(start)..off(i)].trim_start_matches('#').trim();
            in_include = word == "include";
            push(&mut job, &text[off(start)..off(i)], SYN_KW, false);
            line_start = false;
            continue;
        }
        // Decorador Python
        if syntax == Syntax::Python && c == '@' && is_ident_start(at(i + 1)) {
            i += 1;
            while i < n && (is_ident(at(i)) || at(i) == '.') {
                i += 1;
            }
            push(&mut job, &text[off(start)..off(i)], SYN_GPIO, false);
            line_start = false;
            continue;
        }
        // Números
        if c.is_ascii_digit() && (start == 0 || !is_ident(at(start - 1))) {
            i += 1;
            while i < n && (at(i).is_ascii_alphanumeric() || at(i) == '.' || at(i) == '_' || (syntax == Syntax::Verilog && at(i) == '\'')) {
                i += 1;
            }
            push(&mut job, &text[off(start)..off(i)], SYN_NUM, false);
            line_start = false;
            continue;
        }
        // Identificadores
        if is_ident_start(c) {
            while i < n && is_ident(at(i)) {
                i += 1;
            }
            let w = &text[off(start)..off(i)];
            let mut j = i;
            while j < n && (at(j) == ' ' || at(j) == '\t') {
                j += 1;
            }
            let call = at(j) == '(';
            let prev_dot = start > 0 && at(start - 1) == '.';
            let color = match syntax {
                Syntax::Python => {
                    if after_def {
                        after_def = false;
                        if call || at(j) == ':' { SYN_FN } else { SYN_TYPE }
                    } else if PY_KW.contains(&w) {
                        after_def = w == "def" || w == "class";
                        SYN_KW
                    } else if PY_GPIO.contains(&w) {
                        SYN_GPIO
                    } else if PY_BUILTINS.contains(&w) && !prev_dot {
                        SYN_TYPE
                    } else if call {
                        SYN_FN
                    } else {
                        TEXT_MAIN
                    }
                }
                Syntax::C => {
                    if C_TYPES.contains(&w) {
                        SYN_TYPE
                    } else if C_KW.contains(&w) {
                        SYN_KW
                    } else if C_GPIO.contains(&w) {
                        SYN_GPIO
                    } else if call {
                        SYN_FN
                    } else if w.len() > 1 && w.chars().all(|c| c.is_ascii_uppercase() || c.is_ascii_digit() || c == '_') {
                        SYN_INC // registradores e constantes (TRISD, LATD0...)
                    } else {
                        TEXT_MAIN
                    }
                }
                Syntax::Verilog => {
                    if V_KW.contains(&w) {
                        SYN_KW
                    } else if call {
                        SYN_FN
                    } else {
                        TEXT_MAIN
                    }
                }
                Syntax::Plain => TEXT_MAIN,
            };
            push(&mut job, w, color, false);
            line_start = false;
            continue;
        }
        // Qualquer outro caractere (agrupa espaços e pontuação)
        i += 1;
        while i < n {
            let d = at(i);
            if is_ident_start(d) || d.is_ascii_digit() || d == '"' || d == '\'' || d == '#' || d == '/' || d == '@' || (d == '<' && in_include) {
                break;
            }
            i += 1;
        }
        let s = &text[off(start)..off(i)];
        if let Some(pos) = s.rfind('\n') {
            line_start = s[pos + 1..].chars().all(|c| c == ' ' || c == '\t');
            in_include = false;
            after_def = false;
        } else if !s.chars().all(|c| c == ' ' || c == '\t') {
            line_start = false;
        }
        push(&mut job, s, TEXT_MAIN, false);
    }
    job
}

#[cfg(test)]
mod tests {
    use super::*;
    fn colors(t: &str, s: Syntax) -> Vec<(String, Color32)> {
        let job = layout(t, s, FontId::monospace(12.0));
        job.sections.iter().map(|sec| (t[sec.byte_range.start.0..sec.byte_range.end.0].to_string(), sec.format.color)).collect()
    }
    #[test]
    fn python_basico() {
        let c = colors("def f(x):  # oi\n    return \"a\" + 3\n", Syntax::Python);
        assert!(c.contains(&("def".into(), SYN_KW)));
        assert!(c.contains(&("f".into(), SYN_FN)));
        assert!(c.contains(&("# oi".into(), SYN_CMT)));
        assert!(c.contains(&("\"a\"".into(), SYN_STR)));
        assert!(c.contains(&("3".into(), SYN_NUM)));
        let joined: String = c.iter().map(|x| x.0.clone()).collect();
        assert_eq!(joined, "def f(x):  # oi\n    return \"a\" + 3\n");
    }
    #[test]
    fn c_include_e_comentario() {
        let c = colors("#include <xc.h>\n/* a\nb */ int x = 0x1F; // fim", Syntax::C);
        assert!(c.contains(&("#include".into(), SYN_KW)));
        assert!(c.contains(&("<xc.h>".into(), SYN_STR)));
        assert!(c.contains(&("/* a\nb */".into(), SYN_CMT)));
        assert!(c.contains(&("int".into(), SYN_TYPE)));
        assert!(c.contains(&("0x1F".into(), SYN_NUM)));
        assert!(c.contains(&("// fim".into(), SYN_CMT)));
    }
    #[test]
    fn verilog_numero() {
        let c = colors("reg [23:0] cont <= 24'd0;", Syntax::Verilog);
        assert!(c.contains(&("reg".into(), SYN_KW)));
        assert!(c.contains(&("24'd0".into(), SYN_NUM)));
    }
}

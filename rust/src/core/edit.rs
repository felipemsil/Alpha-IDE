//! Operações do editor sobre o texto, com cursores em índice de caractere
//! (o mesmo que o egui usa). Funções puras, testadas sem janela.

pub fn byte_of(text: &str, ci: usize) -> usize {
    text.char_indices().nth(ci).map(|(b, _)| b).unwrap_or(text.len())
}

pub fn char_of(text: &str, bi: usize) -> usize {
    text[..bi.min(text.len())].chars().count()
}

/// Início (em bytes) da linha que contém o byte `b`.
pub fn line_start(text: &str, b: usize) -> usize {
    text[..b].rfind('\n').map(|i| i + 1).unwrap_or(0)
}

pub fn line_end(text: &str, b: usize) -> usize {
    text[b..].find('\n').map(|i| b + i).unwrap_or(text.len())
}

/// Linha e coluna (1-based) de um cursor em caracteres.
pub fn line_col(text: &str, ci: usize) -> (usize, usize) {
    let b = byte_of(text, ci);
    let line = text[..b].matches('\n').count() + 1;
    let col = text[line_start(text, b)..b].chars().count() + 1;
    (line, col)
}

/// Cursor (caractere) do início da linha `line` (1-based).
pub fn line_to_char(text: &str, line: usize) -> usize {
    if line <= 1 {
        return 0;
    }
    let mut n = 1;
    for (i, c) in text.char_indices() {
        if c == '\n' {
            n += 1;
            if n == line {
                return char_of(text, i + 1);
            }
        }
    }
    text.chars().count()
}

pub const INDENT: &str = "    ";

/// Enter com indentação: mantém a da linha e acrescenta depois de ':' ou '{'.
/// Entre '{' e '}' abre o bloco em três linhas. Retorna o novo cursor.
pub fn newline(text: &mut String, start: usize, end: usize) -> usize {
    let (bs, be) = (byte_of(text, start), byte_of(text, end));
    let ls = line_start(text, bs);
    let indent: String = text[ls..].chars().take_while(|c| *c == ' ' || *c == '\t').collect();
    let before = text[ls..bs].trim_end();
    let after_char = text[be..].chars().next();
    let opens = before.ends_with(':') || before.ends_with('{') || before.ends_with('(') || before.ends_with('[');
    let mut ins = format!("\n{indent}");
    if opens {
        ins.push_str(INDENT);
    }
    let cursor_len = ins.chars().count();
    let closes_pair = matches!((before.chars().last(), after_char), (Some('{'), Some('}')) | (Some('('), Some(')')) | (Some('['), Some(']')));
    if closes_pair {
        ins.push_str(&format!("\n{indent}"));
    }
    text.replace_range(bs..be, &ins);
    start + cursor_len
}

/// Faixa de linhas (bytes) que a seleção toca.
fn lines_span(text: &str, start: usize, end: usize) -> (usize, usize) {
    let (bs, mut be) = (byte_of(text, start), byte_of(text, end));
    if be > bs && text[..be].ends_with('\n') {
        be -= 1;
    }
    (line_start(text, bs), line_end(text, be))
}

/// Tab com seleção de várias linhas: indenta (ou desindenta) todas.
/// Retorna a nova seleção (início, fim) em caracteres.
pub fn indent_lines(text: &mut String, start: usize, end: usize, out: bool) -> (usize, usize) {
    let (ls, le) = lines_span(text, start, end);
    let block = &text[ls..le];
    let new: Vec<String> = block
        .split('\n')
        .map(|l| {
            if out {
                let n = l.chars().take(4).take_while(|c| *c == ' ').count();
                if n == 0 && l.starts_with('\t') { l[1..].to_string() } else { l[n..].to_string() }
            } else if l.is_empty() {
                l.to_string()
            } else {
                format!("{INDENT}{l}")
            }
        })
        .collect();
    let new = new.join("\n");
    let s = char_of(text, ls);
    let n = new.chars().count();
    text.replace_range(ls..le, &new);
    (s, s + n)
}

/// Ctrl+/ : comenta ou descomenta as linhas.
pub fn toggle_comment(text: &mut String, start: usize, end: usize, mark: &str) -> (usize, usize) {
    let (ls, le) = lines_span(text, start, end);
    let block = &text[ls..le];
    let lines: Vec<&str> = block.split('\n').collect();
    let all = lines.iter().filter(|l| !l.trim().is_empty()).all(|l| l.trim_start().starts_with(mark));
    let new: Vec<String> = lines
        .iter()
        .map(|l| {
            if l.trim().is_empty() {
                return l.to_string();
            }
            let ind = l.len() - l.trim_start().len();
            if all {
                let rest = &l[ind + mark.len()..];
                format!("{}{}", &l[..ind], rest.strip_prefix(' ').unwrap_or(rest))
            } else {
                format!("{}{mark} {}", &l[..ind], &l[ind..])
            }
        })
        .collect();
    let new = new.join("\n");
    let s = char_of(text, ls);
    let n = new.chars().count();
    text.replace_range(ls..le, &new);
    (s, s + n)
}

/// Ctrl+D: duplica a linha (ou as linhas selecionadas). Retorna o novo cursor.
pub fn duplicate_line(text: &mut String, start: usize, end: usize) -> usize {
    let (ls, le) = lines_span(text, start, end);
    let block = text[ls..le].to_string();
    text.insert_str(le, &format!("\n{block}"));
    end + block.chars().count() + 1
}

const PAIRS: [(char, char); 5] = [('(', ')'), ('[', ']'), ('{', '}'), ('"', '"'), ('\'', '\'')];

pub enum Typed {
    /// O caractere foi tratado; novo cursor.
    Handled(usize),
    /// Deixe o editor inserir normalmente.
    Normal,
}

/// Pares automáticos: abre o par, pula o fechamento já existente, envolve a seleção.
pub fn type_char(text: &mut String, start: usize, end: usize, c: char) -> Typed {
    let (bs, be) = (byte_of(text, start), byte_of(text, end));
    let next = text[be..].chars().next();
    let prev = text[..bs].chars().last();
    if start == end && next == Some(c) && PAIRS.iter().any(|p| p.1 == c) {
        return Typed::Handled(start + 1);
    }
    if let Some(&(o, cl)) = PAIRS.iter().find(|p| p.0 == c) {
        if start != end {
            let sel = text[bs..be].to_string();
            text.replace_range(bs..be, &format!("{o}{sel}{cl}"));
            return Typed::Handled(end + 2);
        }
        let is_quote = o == cl;
        // Aspas depois de letra (it's) ou antes de palavra: insere só uma.
        if is_quote && (prev.is_some_and(|p| p.is_alphanumeric()) || next.is_some_and(|n| n.is_alphanumeric())) {
            return Typed::Normal;
        }
        if !is_quote && next.is_some_and(|n| n.is_alphanumeric()) {
            return Typed::Normal;
        }
        text.insert_str(bs, &format!("{o}{cl}"));
        return Typed::Handled(start + 1);
    }
    Typed::Normal
}

/// Backspace entre um par vazio apaga os dois. Retorna o novo cursor se tratou.
pub fn backspace_pair(text: &mut String, cursor: usize) -> Option<usize> {
    if cursor == 0 {
        return None;
    }
    let b = byte_of(text, cursor);
    let prev = text[..b].chars().last()?;
    let next = text[b..].chars().next()?;
    if PAIRS.iter().any(|p| p.0 == prev && p.1 == next) {
        let pb = b - prev.len_utf8();
        text.replace_range(pb..b + next.len_utf8(), "");
        return Some(cursor - 1);
    }
    None
}

/// Palavra antes do cursor (para snippets e completions). Retorna (início em chars, palavra).
pub fn word_before(text: &str, cursor: usize) -> (usize, String) {
    let b = byte_of(text, cursor);
    let s: String = text[..b].chars().rev().take_while(|c| c.is_alphanumeric() || *c == '_' || *c == '.').collect();
    let w: String = s.chars().rev().collect();
    (cursor - w.chars().count(), w)
}

/// Expande um snippet: substitui a palavra e põe o cursor no primeiro $1.
/// O corpo é indentado como a linha atual. Retorna o novo cursor.
pub fn expand_snippet(text: &mut String, word_start: usize, cursor: usize, body: &str) -> usize {
    let bs = byte_of(text, word_start);
    let be = byte_of(text, cursor);
    let ls = line_start(text, bs);
    let indent: String = text[ls..].chars().take_while(|c| *c == ' ' || *c == '\t').collect();
    let body = body.trim_end_matches('\n').replace('\n', &format!("\n{indent}"));
    let pos = body.find("$1");
    let clean = body.replace("$1", "").replace("$2", "");
    text.replace_range(bs..be, &clean);
    let off = pos.map(|p| body[..p].replace("$2", "").chars().count()).unwrap_or(clean.chars().count());
    word_start + off
}

/// Todas as ocorrências (em chars) de `needle`.
pub fn find_all(text: &str, needle: &str, case: bool) -> Vec<(usize, usize)> {
    if needle.is_empty() {
        return vec![];
    }
    let (h, n) = if case { (text.to_string(), needle.to_string()) } else { (text.to_lowercase(), needle.to_lowercase()) };
    // to_lowercase pode mudar o tamanho de alguns caracteres; se mudar, busca exata.
    let (h, n) = if h.len() == text.len() { (h, n) } else { (text.to_string(), needle.to_string()) };
    let nlen = n.chars().count();
    let mut out = vec![];
    let mut from = 0;
    while let Some(i) = h[from..].find(&n) {
        let b = from + i;
        let c = char_of(text, b);
        out.push((c, c + nlen));
        from = b + n.len().max(1);
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn enter_indenta() {
        let mut t = String::from("def f():");
        let c = newline(&mut t, 8, 8);
        assert_eq!(t, "def f():\n    ");
        assert_eq!(c, 13);
        let mut t = String::from("void main(void) {}");
        let c = newline(&mut t, 17, 17);
        assert_eq!(t, "void main(void) {\n    \n}");
        assert_eq!(c, 22);
    }
    #[test]
    fn indentar_e_comentar() {
        let mut t = String::from("a\nb\nc");
        let (s, e) = indent_lines(&mut t, 0, 3, false);
        assert_eq!(t, "    a\n    b\nc");
        indent_lines(&mut t, s, e, true);
        assert_eq!(t, "a\nb\nc");
        let mut t = String::from("  x = 1\n  y = 2");
        toggle_comment(&mut t, 0, 10, "#");
        assert_eq!(t, "  # x = 1\n  # y = 2");
        toggle_comment(&mut t, 0, 14, "#");
        assert_eq!(t, "  x = 1\n  y = 2");
    }
    #[test]
    fn pares() {
        let mut t = String::from("f");
        assert!(matches!(type_char(&mut t, 1, 1, '('), Typed::Handled(2)));
        assert_eq!(t, "f()");
        assert!(matches!(type_char(&mut t, 2, 2, ')'), Typed::Handled(3)));
        assert_eq!(t, "f()");
        assert_eq!(backspace_pair(&mut t, 2), Some(1));
        assert_eq!(t, "f");
        let mut t = String::from("it");
        assert!(matches!(type_char(&mut t, 2, 2, '\''), Typed::Normal));
    }
    #[test]
    fn duplicar_snippet_busca() {
        let mut t = String::from("ab\ncd");
        duplicate_line(&mut t, 1, 1);
        assert_eq!(t, "ab\nab\ncd");
        let mut t = String::from("    for");
        let c = expand_snippet(&mut t, 4, 7, "for (int i = 0; i < $1; i++) {\n    \n}\n");
        assert_eq!(t, "    for (int i = 0; i < ; i++) {\n        \n    }");
        assert_eq!(c, 4 + "for (int i = 0; i < ".len());
        assert_eq!(find_all("Aba aBa", "aba", false), vec![(0, 3), (4, 7)]);
        assert_eq!(line_col("a\nbçd", 4), (2, 3));
        assert_eq!(line_to_char("a\nbçd\ne", 3), 6);
    }
}

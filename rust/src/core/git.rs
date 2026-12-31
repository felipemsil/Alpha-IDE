//! Controle de versões (Git) do projeto aberto.
//!
//! O repositório fica dentro da pasta de trabalho do projeto (`.git/`), e por isso vai junto para o
//! arquivo .alf a cada gravação: o histórico acompanha o projeto, como num .docx com versões.
//! `build/` fica de fora do Git pelo `.gitignore` criado ao começar.
use super::runner::Step;
use std::path::{Path, PathBuf};

/// Conteúdo do `.gitignore` criado ao começar o controle de versões.
pub const GITIGNORE: &str = "# Arquivos gerados pela compilação (o .alf guarda, o Git não precisa)\nbuild/\n";

pub fn git_exe() -> Option<PathBuf> {
    super::runner::which("git")
}

/// O projeto já tem repositório Git?
pub fn is_repo(dir: &Path) -> bool {
    dir.join(".git").exists()
}

fn step(dir: &Path, args: &[&str], timeout: u64) -> Step {
    Step::new("git", args.iter().map(|s| s.to_string()).collect()).cwd(dir).timeout(timeout)
}

/// Começa o controle de versões: `git init` com o ramo `main` e o `.gitignore`.
pub fn init_steps(dir: &Path) -> std::io::Result<Vec<Step>> {
    let gi = dir.join(".gitignore");
    if !gi.exists() {
        std::fs::write(&gi, GITIGNORE)?;
    }
    Ok(vec![step(dir, &["init", "-b", "main"], 30)])
}

pub fn status_step(dir: &Path) -> Step {
    step(dir, &["status", "--short", "--branch"], 30)
}

pub fn log_step(dir: &Path) -> Step {
    step(dir, &["log", "--oneline", "--decorate", "-20"], 30)
}

pub fn diff_step(dir: &Path) -> Step {
    step(dir, &["diff", "--stat"], 30)
}

/// Mensagem de commit limpa, ou o motivo de não servir.
pub fn clean_message(msg: &str) -> Result<String, String> {
    let m = msg.trim();
    if m.is_empty() {
        return Err("Escreva o que mudou nesta versão.".into());
    }
    Ok(m.to_string())
}

/// Salva uma versão: `git add -A` e `git commit -m`.
pub fn commit_steps(dir: &Path, msg: &str) -> Result<Vec<Step>, String> {
    let m = clean_message(msg)?;
    Ok(vec![step(dir, &["add", "-A"], 30), step(dir, &["commit", "-m", &m], 30)])
}

/// Nome e e-mail do autor, gravados só neste repositório (não mexe na configuração global).
pub fn identity_steps(dir: &Path, name: &str, email: &str) -> Result<Vec<Step>, String> {
    let (n, e) = (name.trim(), email.trim());
    if n.is_empty() || !e.contains('@') || e.contains(char::is_whitespace) {
        return Err("Informe o nome e um e-mail válido para assinar as versões.".into());
    }
    Ok(vec![step(dir, &["config", "user.name", n], 15), step(dir, &["config", "user.email", e], 15)])
}

/// Confere o endereço do repositório remoto (https://… ou git@…).
pub fn clean_remote(url: &str) -> Result<String, String> {
    let u = url.trim();
    let ok = (u.starts_with("https://") || u.starts_with("git@") || u.starts_with("ssh://"))
        && !u.contains(char::is_whitespace)
        && u.len() > 10;
    if ok { Ok(u.to_string()) } else { Err("Use o endereço do repositório, como https://github.com/usuario/projeto.git".into()) }
}

/// Liga (ou troca) o repositório remoto `origin`.
pub fn remote_step(dir: &Path, url: &str, has_origin: bool) -> Result<Step, String> {
    let u = clean_remote(url)?;
    Ok(if has_origin { step(dir, &["remote", "set-url", "origin", &u], 15) } else { step(dir, &["remote", "add", "origin", &u], 15) })
}

/// Envia as versões para o `origin` (o Git para Windows pede o login numa janela, se precisar).
pub fn push_step(dir: &Path) -> Step {
    step(dir, &["push", "-u", "origin", "HEAD"], 180)
}

/// Recebe as versões do `origin`, só se não precisar juntar nada à mão.
pub fn pull_step(dir: &Path) -> Step {
    step(dir, &["pull", "--ff-only"], 180)
}

/// Roda um `git` rápido e devolve a saída (para preencher a janela).
fn quick(dir: &Path, args: &[&str]) -> Option<String> {
    let mut cmd = std::process::Command::new("git");
    cmd.args(args).current_dir(dir).stdin(std::process::Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let out = cmd.output().ok()?;
    if !out.status.success() {
        return None;
    }
    let s = String::from_utf8_lossy(&out.stdout).trim().to_string();
    (!s.is_empty()).then_some(s)
}

/// Endereço do `origin`, se houver.
pub fn origin(dir: &Path) -> Option<String> {
    quick(dir, &["remote", "get-url", "origin"])
}

/// O Git já sabe o nome e o e-mail de quem assina as versões (neste repositório ou no global)?
pub fn has_identity(dir: &Path) -> bool {
    quick(dir, &["config", "user.name"]).is_some() && quick(dir, &["config", "user.email"]).is_some()
}

/// Ramo atual.
pub fn branch(dir: &Path) -> Option<String> {
    quick(dir, &["rev-parse", "--abbrev-ref", "HEAD"])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mensagem_e_endereco() {
        assert!(clean_message("  ").is_err());
        assert_eq!(clean_message(" pisca o LED ").unwrap(), "pisca o LED");
        assert!(clean_remote("https://github.com/felipe/pisca.git").is_ok());
        assert!(clean_remote("git@github.com:felipe/pisca.git").is_ok());
        assert!(clean_remote("github.com/x").is_err());
        assert!(clean_remote("https://github.com/a b").is_err());
        assert!(identity_steps(Path::new("."), "Felipe", "sem-arroba").is_err());
    }

    #[test]
    fn commit_monta_add_e_commit() {
        let s = commit_steps(Path::new("/p"), "primeira versão").unwrap();
        assert_eq!(s[0].args, ["add", "-A"]);
        assert_eq!(s[1].args, ["commit", "-m", "primeira versão"]);
        assert_eq!(remote_step(Path::new("/p"), "https://github.com/a/b.git", true).unwrap().args, ["remote", "set-url", "origin", "https://github.com/a/b.git"]);
    }

    /// Fluxo de verdade com o git da máquina (pula se não houver git).
    #[test]
    fn comeca_salva_versao_e_le_o_remoto() {
        if git_exe().is_none() {
            return;
        }
        let dir = std::env::temp_dir().join(format!("alpha_git_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join("build")).unwrap();
        std::fs::write(dir.join("main.c"), "void main(void) {}\n").unwrap();
        std::fs::write(dir.join("build/main.hex"), ":00000001FF\n").unwrap();
        let run = |s: &Step| {
            let ok = std::process::Command::new(&s.program).args(&s.args).current_dir(s.cwd.as_ref().unwrap()).status().unwrap().success();
            assert!(ok, "{}", s.command_line());
        };
        for s in init_steps(&dir).unwrap() {
            run(&s);
        }
        assert!(is_repo(&dir));
        for s in identity_steps(&dir, "Teste", "teste@exemplo.com").unwrap() {
            run(&s);
        }
        assert!(has_identity(&dir));
        for s in commit_steps(&dir, "primeira versão").unwrap() {
            run(&s);
        }
        let files = quick(&dir, &["ls-files"]).unwrap();
        assert!(files.contains("main.c") && files.contains(".gitignore") && !files.contains("build/"));
        assert_eq!(branch(&dir).as_deref(), Some("main"));
        assert_eq!(origin(&dir), None);
        run(&remote_step(&dir, "https://github.com/exemplo/pisca.git", false).unwrap());
        assert_eq!(origin(&dir).as_deref(), Some("https://github.com/exemplo/pisca.git"));
        let _ = std::fs::remove_dir_all(&dir);
    }
}

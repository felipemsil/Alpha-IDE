//! O projeto `.alf` é um arquivo só (um .zip, como o .docx do Word): para quem usa, é um arquivo
//! que abre com dois cliques; para a IDE, é uma pasta. Ao abrir, a IDE desempacota o .alf numa
//! pasta de trabalho dela (`%LOCALAPPDATA%\AlphaIDE\abertos\…`), onde o compilador, o depurador e
//! a gravação trabalham com arquivos de verdade, e grava tudo de volta no .alf a cada mudança.
//!
//! Ao lado da pasta de trabalho fica `sessao.json`, com o .alf de origem e a assinatura do que foi
//! gravado por último. Se a IDE fechar sem gravar, na próxima abertura o que mudou volta ao .alf.
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};

const SESSAO: &str = "sessao.json";
/// Arquivos que nunca entram no .alf.
const FORA: &[&str] = &["desktop.ini", "Thumbs.db", ".DS_Store"];

#[derive(Serialize, Deserialize, Clone, Debug)]
struct Sessao {
    /// O arquivo .alf de onde a pasta veio.
    origem: PathBuf,
    /// Assinatura da pasta quando foi gravada no .alf.
    assinatura: String,
    /// Data de modificação do .alf logo depois de gravado (nanossegundos).
    gravado: u128,
}

fn has_alf_ext(p: &Path) -> bool {
    p.extension().is_some_and(|e| e.eq_ignore_ascii_case(crate::familia::EXTENSAO_PROJETO))
}

/// É um projeto .alf no formato de arquivo único (um .zip)?
pub fn is_package(p: &Path) -> bool {
    if !has_alf_ext(p) || !p.is_file() {
        return false;
    }
    let mut magic = [0u8; 4];
    std::fs::File::open(p).and_then(|mut f| f.read_exact(&mut magic)).is_ok() && magic[..2] == *b"PK"
}

/// Pasta onde ficam as pastas de trabalho dos projetos abertos.
pub fn root() -> PathBuf {
    let r = match std::env::var_os("ALPHA_IDE_ROOT") {
        Some(p) => PathBuf::from(p).join(".abertos"),
        None => dirs::data_local_dir().unwrap_or_else(std::env::temp_dir).join("AlphaIDE").join("abertos"),
    };
    let _ = std::fs::create_dir_all(&r);
    r
}

fn absolute(p: &Path) -> PathBuf {
    std::fs::canonicalize(p).unwrap_or_else(|_| std::path::absolute(p).unwrap_or_else(|_| p.to_path_buf()))
}

fn same(a: &Path, b: &Path) -> bool {
    let (a, b) = (absolute(a), absolute(b));
    if cfg!(windows) { a.to_string_lossy().eq_ignore_ascii_case(&b.to_string_lossy()) } else { a == b }
}

/// Pasta de trabalho de um .alf: `abertos/<código do caminho>/<nome>`.
pub fn workdir_for(alf: &Path) -> PathBuf {
    let key = absolute(alf).to_string_lossy().to_lowercase();
    let h = Sha256::digest(key.as_bytes());
    let code: String = h.iter().take(8).map(|b| format!("{b:02x}")).collect();
    let name = alf.file_stem().unwrap_or_default();
    root().join(code).join(name)
}

fn sessao_path(dir: &Path) -> PathBuf {
    dir.parent().unwrap_or(dir).join(SESSAO)
}

fn read_sessao(dir: &Path) -> Option<Sessao> {
    serde_json::from_str(&std::fs::read_to_string(sessao_path(dir)).ok()?).ok()
}

fn write_sessao(dir: &Path, s: &Sessao) {
    let _ = std::fs::write(sessao_path(dir), serde_json::to_string_pretty(s).unwrap_or_default());
}

/// O .alf de onde veio uma pasta de trabalho (None se não for uma).
pub fn origin_of(dir: &Path) -> Option<PathBuf> {
    read_sessao(dir).map(|s| s.origem)
}

fn stamp(alf: &Path) -> u128 {
    std::fs::metadata(alf)
        .and_then(|m| m.modified())
        .ok()
        .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
        .map_or(0, |d| d.as_nanos())
}

/// Todos os arquivos da pasta, com o caminho relativo (com `/`), em ordem.
fn files(dir: &Path) -> Vec<(String, PathBuf)> {
    fn walk(base: &Path, d: &Path, out: &mut Vec<(String, PathBuf)>) {
        let Ok(rd) = std::fs::read_dir(d) else { return };
        for e in rd.flatten() {
            let p = e.path();
            let name = e.file_name().to_string_lossy().into_owned();
            if FORA.contains(&name.as_str()) || name.ends_with(".alf.salvando") {
                continue;
            }
            // Travas do Git (index.lock e afins) existem só enquanto um comando roda.
            if name.ends_with(".lock") && p.strip_prefix(base).is_ok_and(|r| r.starts_with(".git")) {
                continue;
            }
            if p.is_dir() {
                walk(base, &p, out);
            } else if p.is_file() {
                let rel = p.strip_prefix(base).unwrap_or(&p).to_string_lossy().replace('\\', "/");
                out.push((rel, p));
            }
        }
    }
    let mut v = Vec::new();
    walk(dir, dir, &mut v);
    v.sort();
    v
}

/// Assinatura da pasta: nomes, tamanhos e datas dos arquivos (muda quando qualquer um muda).
pub fn signature(dir: &Path) -> String {
    let mut h = Sha256::new();
    for (rel, p) in files(dir) {
        let m = std::fs::metadata(&p).ok();
        let len = m.as_ref().map_or(0, |m| m.len());
        let t = m
            .and_then(|m| m.modified().ok())
            .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
            .map_or(0, |d| d.as_nanos());
        h.update(format!("{rel}\0{len}\0{t}\n").as_bytes());
    }
    h.finalize().iter().take(12).map(|b| format!("{b:02x}")).collect()
}

/// Grava a pasta inteira no .alf. Escreve primeiro num arquivo ao lado e só então troca, para o
/// .alf nunca ficar pela metade.
pub fn pack(dir: &Path, alf: &Path) -> Result<(), String> {
    let name = alf.file_name().unwrap_or_default().to_string_lossy().into_owned();
    let tmp = alf.with_file_name(format!(".{name}.salvando"));
    let res = (|| -> std::io::Result<()> {
        if let Some(parent) = alf.parent() {
            std::fs::create_dir_all(parent)?;
        }
        let f = std::fs::File::create(&tmp)?;
        let mut z = zip::ZipWriter::new(f);
        let mut o = zip::write::SimpleFileOptions::default().compression_method(zip::CompressionMethod::Deflated);
        {
            use chrono::{Datelike, Timelike};
            let n = chrono::Local::now();
            if let Ok(t) = zip::DateTime::from_date_and_time(n.year() as u16, n.month() as u8, n.day() as u8, n.hour() as u8, n.minute() as u8, n.second() as u8) {
                o = o.last_modified_time(t);
            }
        }
        let mut list = files(dir);
        // projeto.json primeiro: é o que identifica o arquivo.
        list.sort_by_key(|(rel, _)| rel != super::project::MANIFEST);
        let mut dirs = std::collections::BTreeSet::new();
        for (rel, p) in &list {
            let mut acc = String::new();
            for part in rel.split('/').collect::<Vec<_>>().iter().rev().skip(1).rev() {
                acc.push_str(part);
                acc.push('/');
                if dirs.insert(acc.clone()) {
                    z.add_directory(acc.as_str(), o)?;
                }
            }
            z.start_file(rel.as_str(), o)?;
            z.write_all(&std::fs::read(p)?)?;
        }
        // Pastas vazias (como build/) também vão, para o projeto voltar igual.
        fn empty_dirs(base: &Path, d: &Path, out: &mut Vec<String>) {
            let Ok(rd) = std::fs::read_dir(d) else { return };
            let mut any = false;
            for e in rd.flatten() {
                any = true;
                if e.path().is_dir() {
                    empty_dirs(base, &e.path(), out);
                }
            }
            if !any && d != base {
                out.push(d.strip_prefix(base).unwrap_or(d).to_string_lossy().replace('\\', "/") + "/");
            }
        }
        let mut empty = Vec::new();
        empty_dirs(dir, dir, &mut empty);
        for e in empty {
            if dirs.insert(e.clone()) {
                z.add_directory(e.as_str(), o)?;
            }
        }
        z.finish()?.sync_all()?;
        std::fs::rename(&tmp, alf)
    })();
    if let Err(e) = res {
        let _ = std::fs::remove_file(&tmp);
        return Err(format!("não consegui gravar {}: {e}", alf.display()));
    }
    Ok(())
}

/// Lê um arquivo de dentro do .alf (até `max` bytes), sem desempacotar.
pub fn read_entry(alf: &Path, name: &str, max: usize) -> Option<Vec<u8>> {
    let f = std::fs::File::open(alf).ok()?;
    let mut z = zip::ZipArchive::new(f).ok()?;
    let e = z.by_name(name).ok()?;
    let mut buf = Vec::new();
    e.take(max as u64).read_to_end(&mut buf).ok()?;
    Some(buf)
}

fn unpack(alf: &Path, dir: &Path) -> Result<(), String> {
    let err = |e: &dyn std::fmt::Display| format!("não consegui abrir {}: {e}", alf.display());
    let f = std::fs::File::open(alf).map_err(|e| err(&e))?;
    let mut z = zip::ZipArchive::new(f).map_err(|e| err(&e))?;
    // Só apaga o que estiver dentro da pasta de trabalho da própria IDE.
    if dir.exists() && dir.starts_with(root()) {
        std::fs::remove_dir_all(dir).map_err(|e| err(&e))?;
    }
    std::fs::create_dir_all(dir).map_err(|e| err(&e))?;
    for i in 0..z.len() {
        let mut e = z.by_index(i).map_err(|e| err(&e))?;
        let Some(rel) = e.enclosed_name() else { continue }; // ignora caminhos que saem da pasta
        let out = dir.join(rel);
        if e.is_dir() {
            std::fs::create_dir_all(&out).map_err(|e| err(&e))?;
        } else {
            if let Some(p) = out.parent() {
                std::fs::create_dir_all(p).map_err(|e| err(&e))?;
            }
            let mut buf = Vec::new();
            e.read_to_end(&mut buf).map_err(|e| err(&e))?;
            std::fs::write(&out, buf).map_err(|e| err(&e))?;
        }
    }
    Ok(())
}

fn mark_saved(dir: &Path, alf: &Path) {
    write_sessao(dir, &Sessao { origem: absolute(alf), assinatura: signature(dir), gravado: stamp(alf) });
}

/// Abre um .alf: devolve a pasta de trabalho, pronta para usar.
pub fn open(alf: &Path) -> Result<PathBuf, String> {
    let dir = workdir_for(alf);
    if dir.is_dir() {
        if let Some(s) = read_sessao(&dir).filter(|s| same(&s.origem, alf)) {
            let changed_here = signature(&dir) != s.assinatura;
            if stamp(alf) == s.gravado {
                // O .alf é o mesmo da última vez: continua da pasta (e grava o que tiver ficado sem gravar).
                if changed_here {
                    pack(&dir, alf)?;
                    mark_saved(&dir, alf);
                    log::info!(target: "alpha_ide::projeto", "Alterações que não tinham ido para {} foram gravadas", alf.display());
                }
                return Ok(dir);
            }
            if changed_here {
                // O .alf mudou por fora e a pasta também: guarda a pasta antes de abrir o .alf novo.
                let bak = dir.with_file_name(format!("conflito-{}", chrono::Local::now().format("%Y%m%d-%H%M%S")));
                let _ = std::fs::rename(&dir, &bak);
                log::warn!(target: "alpha_ide::projeto", "{} mudou fora da IDE; a cópia que estava aberta ficou em {}", alf.display(), bak.display());
            }
        }
    }
    unpack(alf, &dir)?;
    mark_saved(&dir, alf);
    Ok(dir)
}

/// Grava a pasta de trabalho no .alf se algo mudou. Devolve se gravou.
pub fn sync(dir: &Path) -> Result<bool, String> {
    let Some(s) = read_sessao(dir) else { return Ok(false) };
    if !dir.is_dir() || (signature(dir) == s.assinatura && s.origem.is_file()) {
        return Ok(false);
    }
    pack(dir, &s.origem)?;
    mark_saved(dir, &s.origem);
    Ok(true)
}

/// Transforma uma pasta de projeto (`Nome.alf/` com projeto.json) no arquivo `Nome.alf`.
/// A pasta antiga fica guardada em `.alpha-antigos/` ao lado, por segurança. Devolve o arquivo.
pub fn from_folder(dir: &Path) -> Result<PathBuf, String> {
    let parent = dir.parent().unwrap_or(Path::new("."));
    let stem = dir.file_stem().unwrap_or_default().to_string_lossy().into_owned();
    let target = parent.join(format!("{stem}.{}", crate::familia::EXTENSAO_PROJETO));
    let keep = parent.join(".alpha-antigos");
    std::fs::create_dir_all(&keep).map_err(|e| format!("não consegui criar {}: {e}", keep.display()))?;
    let mut bak = keep.join(dir.file_name().unwrap_or_default());
    let mut n = 2;
    while bak.exists() {
        bak = keep.join(format!("{stem}-{n}.alf"));
        n += 1;
    }
    std::fs::rename(dir, &bak).map_err(|e| format!("não consegui mover {}: {e}", dir.display()))?;
    if let Err(e) = pack(&bak, &target) {
        let _ = std::fs::rename(&bak, dir);
        return Err(e);
    }
    log::info!(target: "alpha_ide::projeto", "Projeto {} virou o arquivo {} (pasta antiga guardada em {})", dir.display(), target.display(), bak.display());
    Ok(target)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn historico_do_git_vai_para_o_alf_sem_as_travas() {
        let dir = std::env::temp_dir().join(format!("alpha_pac_git_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join(".git/refs")).unwrap();
        std::fs::write(dir.join(".git/HEAD"), "ref: refs/heads/main\n").unwrap();
        std::fs::write(dir.join(".git/index.lock"), "x").unwrap();
        std::fs::write(dir.join("main.c"), "x").unwrap();
        let names: Vec<String> = files(&dir).into_iter().map(|(r, _)| r).collect();
        assert!(names.contains(&".git/HEAD".to_string()) && names.contains(&"main.c".to_string()));
        assert!(!names.iter().any(|n| n.ends_with(".lock")));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn empacota_abre_e_grava_de_volta() {
        let base = std::env::temp_dir().join(format!("alpha_pacote_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        let src = base.join("src");
        std::fs::create_dir_all(src.join("build")).unwrap();
        std::fs::create_dir_all(src.join("lib")).unwrap();
        std::fs::write(src.join("projeto.json"), "{}").unwrap();
        std::fs::write(src.join("main.py"), "print(1)").unwrap();
        std::fs::write(src.join("lib/x.py"), "y = 2").unwrap();
        std::fs::write(src.join("desktop.ini"), "x").unwrap();
        let alf = base.join("teste.alf");
        pack(&src, &alf).unwrap();
        assert!(is_package(&alf));
        assert_eq!(read_entry(&alf, "main.py", 100).unwrap(), b"print(1)");
        assert!(read_entry(&alf, "desktop.ini", 100).is_none());

        let dir = open(&alf).unwrap();
        assert!(dir.join("lib/x.py").is_file() && dir.join("build").is_dir());
        assert!(same(&origin_of(&dir).unwrap(), &alf));
        assert!(!sync(&dir).unwrap(), "sem mudança não grava");
        std::thread::sleep(std::time::Duration::from_millis(20));
        std::fs::write(dir.join("main.py"), "print(2)").unwrap();
        assert!(sync(&dir).unwrap());
        assert_eq!(read_entry(&alf, "main.py", 100).unwrap(), b"print(2)");
        // Reabrir não perde nada; mudança que não foi gravada é gravada ao abrir.
        std::thread::sleep(std::time::Duration::from_millis(20));
        std::fs::write(dir.join("novo.py"), "z").unwrap();
        assert_eq!(open(&alf).unwrap(), dir);
        assert_eq!(read_entry(&alf, "novo.py", 100).unwrap(), b"z");

        // Pasta antiga vira arquivo; a pasta fica guardada.
        let old = base.join("velho.alf");
        std::fs::create_dir_all(&old).unwrap();
        std::fs::write(old.join("projeto.json"), "{}").unwrap();
        let f = from_folder(&old).unwrap();
        assert_eq!(f, old);
        assert!(is_package(&f) && base.join(".alpha-antigos/velho.alf/projeto.json").is_file());
        let _ = std::fs::remove_dir_all(dir.parent().unwrap());
        let _ = std::fs::remove_dir_all(&base);
    }
}

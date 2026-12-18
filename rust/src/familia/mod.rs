//! O que a Alpha IDE tem em comum com o PneumaCAD e o EletroSim (a "família" de apps de engenharia):
//! logo no mesmo padrão (letra branca dobrada num quadrado de cantos arredondados, com três letras
//! embaixo), ícone do arquivo de projeto, tela de carregamento e tela de início em galeria.
//!
//! Este módulo não depende da interface da IDE, para poder virar o crate compartilhado da família
//! (veja `docs/FAMILIA.md`).
pub mod logo;
pub mod splash;

/// Formato de projeto de cada app da família.
pub const EXTENSAO_PROJETO: &str = "alf";

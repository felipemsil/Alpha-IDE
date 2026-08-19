"""
core/project_header.py — Cabeçalho de comentário para novos projetos.
Usado pelo wizard de Novo Projeto (Tarefa 14/15).
"""


def build_project_header(language: str, board: str | None, project_name: str) -> str:
    """
    Gera bloco de comentário inicial para um arquivo de projeto.

    language: "python" | "c" | "ino"
    board:    label da placa (ex: "ESP32") ou None/vazio para auto-detectar
    """
    comment = "#" if language == "python" else "//"
    board_label = board if board else "Auto-detectar (indefinida)"
    lang_label  = {"python": "Python", "c": "C", "ino": "Arduino (.ino)"}.get(
        language, language
    )

    lines = [
        f"{comment} Projeto: {project_name}",
        f"{comment} Linguagem: {lang_label}",
        f"{comment} Placa: {board_label}",
        f"{comment} Gerado por Wolf Pi 0 GPIO IDE",
        "",
        "",
    ]
    return "\n".join(lines)

from datetime import date, datetime
import sqlite3
from flask import Flask, flash, redirect, render_template, request, session, url_for

app = Flask(__name__)
app.secret_key = "uma_chave_muito_secreta_e_segura_123"

DATABASE = "barbearia.db"
HORARIOS_PADRAO = [
    "08:00",
    "09:00",
    "10:00",
    "11:00",
    "14:00",
    "15:00",
    "16:00",
    "17:00",
]
SENHA_ADMIN = "1234"


def conectar_banco():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def inicializar_banco():
    conn = conectar_banco()
    cursor = conn.cursor()

    # Cria tabela de barbeiros
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS barbeiros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL UNIQUE
        )
    """)

    # Cria tabela de agendamentos
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS agendamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            barbeiro_id INTEGER NOT NULL,
            data TEXT NOT NULL,
            horario TEXT NOT NULL,
            disponivel INTEGER DEFAULT 1,
            cliente TEXT DEFAULT '',
            telefone TEXT DEFAULT '',
            FOREIGN KEY (barbeiro_id) REFERENCES barbeiros (id) ON DELETE CASCADE,
            UNIQUE(barbeiro_id, data, horario)
        )
    """)

    conn.commit()
    conn.close()


inicializar_banco()


def listar_barbeiros():
    conn = conectar_banco()
    cursor = conn.cursor()
    cursor.execute("SELECT id, nome FROM barbeiros")
    lista = cursor.fetchall()
    conn.close()
    return lista


def garantir_horarios_do_dia(barbeiro_id, data_str):
    conn = conectar_banco()
    cursor = conn.cursor()

    for h in HORARIOS_PADRAO:
        cursor.execute(
            "INSERT OR IGNORE INTO agendamentos (barbeiro_id, data, horario, disponivel, cliente, telefone) VALUES (?, ?, ?, 1, '', '')",
            (barbeiro_id, data_str, h),
        )
    conn.commit()
    conn.close()


# TELA DO CLIENTE
@app.route("/")
def index():
    lista_barbeiros = listar_barbeiros()
    data_hoje_str = date.today().strftime("%Y-%m-%d")

    if not lista_barbeiros:
        return render_template(
            "index.html",
            barbeiros=[],
            barbeiro_atual=None,
            horarios={},
            data_selecionada=data_hoje_str,
            data_hoje=data_hoje_str,
            data_exibicao=datetime.strptime(data_hoje_str, "%Y-%m-%d").strftime(
                "%d/%m/%Y"
            ),
        )

    data_selecionada = request.args.get("data", data_hoje_str)
    barbeiro_id = request.args.get("barbeiro_id", type=int)
    barbeiro_atual = next(
        (b for b in lista_barbeiros if b["id"] == barbeiro_id),
        lista_barbeiros[0],
    )

    garantir_horarios_do_dia(barbeiro_atual["id"], data_selecionada)

    conn = conectar_banco()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT horario, disponivel FROM agendamentos WHERE barbeiro_id = ? AND data = ? ORDER BY horario",
        (barbeiro_atual["id"], data_selecionada),
    )

    agendamentos = cursor.fetchall()
    conn.close()

    agora = datetime.now()
    horarios_formatados = {}

    for linha in agendamentos:
        hora_str = linha["horario"]
        disponivel = bool(linha["disponivel"])

        if data_selecionada == data_hoje_str:
            hora_obj = datetime.strptime(hora_str, "%H:%M").time()
            if hora_obj < agora.time():
                disponivel = False

        horarios_formatados[hora_str] = {"disponivel": disponivel}

    data_formatada_exibicao = datetime.strptime(data_selecionada, "%Y-%m-%d").strftime(
        "%d/%m/%Y"
    )

    return render_template(
        "index.html",
        barbeiros=lista_barbeiros,
        barbeiro_atual=barbeiro_atual,
        horarios=horarios_formatados,
        data_selecionada=data_selecionada,
        data_exibicao=data_formatada_exibicao,
        data_hoje=data_hoje_str,
    )


# MARCAR HORÁRIO
@app.route("/agendar", methods=["POST"])
def agendar():
    barbeiro_id = request.form.get("barbeiro_id")
    horario = request.form.get("horario")
    nome = request.form.get("nome")
    telefone = request.form.get("telefone", "").strip()
    data_selecionada = request.form.get("data")

    telefone_limpo = "".join(filter(str.isdigit, telefone))

    if barbeiro_id and horario and nome and data_selecionada and telefone_limpo:
        conn = conectar_banco()
        cursor = conn.cursor()
        cursor.execute(
            """UPDATE agendamentos 
               SET disponivel = 0, cliente = ?, telefone = ? 
               WHERE barbeiro_id = ? AND data = ? AND horario = ? AND disponivel = 1""",
            (nome, telefone_limpo, barbeiro_id, data_selecionada, horario),
        )
        conn.commit()

        if cursor.rowcount > 0:
            flash("Agendamento realizado com sucesso!", "sucesso")
        else:
            flash("Desculpe, este horário acabou de ser ocupado!", "erro")
        conn.close()
    else:
        flash("Por favor, preencha todos os campos corretamente.", "erro")

    return redirect(url_for("index", barbeiro_id=barbeiro_id, data=data_selecionada))


# LOGIN ADMINISTRATIVO
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if request.form.get("senha") == SENHA_ADMIN:
            session["logado"] = True
            return redirect(url_for("admin"))
        return render_template("login.html", erro="Senha incorreta!")
    return render_template("login.html")


# LOGOUT
@app.route("/logout")
def logout():
    session.pop("logado", None)
    return redirect(url_for("index"))


# PAINEL DO BARBEIRO (PROTEGIDO)
@app.route("/admin")
def admin():
    if not session.get("logado"):
        return redirect(url_for("login"))

    lista_barbeiros = listar_barbeiros()
    data_selecionada = request.args.get("data", date.today().strftime("%Y-%m-%d"))
    data_formatada_exibicao = datetime.strptime(data_selecionada, "%Y-%m-%d").strftime(
        "%d/%m/%Y"
    )

    if not lista_barbeiros:
        return render_template(
            "barbeiro.html",
            barbeiros=[],
            barbeiro_atual=None,
            horarios={},
            data_selecionada=data_selecionada,
            data_exibicao=data_formatada_exibicao,
        )

    barbeiro_id = request.args.get("barbeiro_id", type=int)
    barbeiro_atual = next(
        (b for b in lista_barbeiros if b["id"] == barbeiro_id),
        lista_barbeiros[0],
    )

    garantir_horarios_do_dia(barbeiro_atual["id"], data_selecionada)

    conn = conectar_banco()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT horario, disponivel, cliente, telefone FROM agendamentos WHERE barbeiro_id = ? AND data = ? ORDER BY horario",
        (barbeiro_atual["id"], data_selecionada),
    )
    horarios_formatados = {
        linha["horario"]: {
            "disponivel": bool(linha["disponivel"]),
            "cliente": linha["cliente"],
            "telefone": linha["telefone"],
        }
        for linha in cursor.fetchall()
    }
    conn.close()

    return render_template(
        "barbeiro.html",
        barbeiros=lista_barbeiros,
        barbeiro_atual=barbeiro_atual,
        horarios=horarios_formatados,
        data_selecionada=data_selecionada,
        data_exibicao=data_formatada_exibicao,
    )


# CADASTRAR NOVO BARBEIRO
@app.route("/cadastrar_barbeiro", methods=["POST"])
def cadastrar_barbeiro():
    if not session.get("logado"):
        return redirect(url_for("login"))

    novo_nome = request.form.get("nome_barbeiro", "").strip()

    if novo_nome:
        conn = conectar_banco()
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO barbeiros (nome) VALUES (?)", (novo_nome,))
            barbeiro_id = cursor.lastrowid
            data_hoje = date.today().strftime("%Y-%m-%d")

            for horario in HORARIOS_PADRAO:
                cursor.execute(
                    "INSERT INTO agendamentos (barbeiro_id, data, horario, disponivel, cliente, telefone) VALUES (?, ?, ?, 1, '', '')",
                    (barbeiro_id, data_hoje, horario),
                )
            conn.commit()
            flash(f"Profissional '{novo_nome}' cadastrado com sucesso!", "sucesso")
            return redirect(url_for("admin", barbeiro_id=barbeiro_id))
        except sqlite3.IntegrityError:
            flash("Este barbeiro já está cadastrado!", "erro")
        finally:
            conn.close()

    return redirect(url_for("admin"))


# EXCLUIR BARBEIRO
@app.route("/excluir_barbeiro", methods=["POST"])
def excluir_barbeiro():
    if not session.get("logado"):
        return redirect(url_for("login"))

    barbeiro_id = request.form.get("barbeiro_id")

    if barbeiro_id:
        conn = conectar_banco()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM barbeiros WHERE id = ?", (barbeiro_id,))
        conn.commit()
        conn.close()
        flash("Profissional removido do sistema!", "sucesso")

    return redirect(url_for("admin"))


# LIBERAR HORÁRIO
@app.route("/liberar", methods=["POST"])
def liberar():
    if not session.get("logado"):
        return redirect(url_for("login"))

    barbeiro_id = request.form.get("barbeiro_id")
    horario = request.form.get("horario")
    data_selecionada = request.form.get("data")

    if barbeiro_id and horario and data_selecionada:
        conn = conectar_banco()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE agendamentos SET disponivel = 1, cliente = '', telefone = '' WHERE barbeiro_id = ? AND data = ? AND horario = ?",
            (barbeiro_id, data_selecionada, horario),
        )
        conn.commit()
        conn.close()
        flash("Horário liberado com sucesso!", "sucesso")

    return redirect(url_for("admin", barbeiro_id=barbeiro_id, data=data_selecionada))


if __name__ == "__main__":
    app.run(debug=True)

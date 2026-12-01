from database.conexao import conectar


def salvar_usuario(nome, email, senha):

    conexao = conectar()
    cursor = conexao.cursor()

    try:

        cursor.execute("""
            INSERT INTO usuarios(nome, email, senha)
            VALUES (%s, %s, %s)
            RETURNING id
        """, (nome, email, senha))

        usuario_id = cursor.fetchone()["id"]

        cursor.execute("""
            INSERT INTO configuracoes_usuario(usuario_id)
            VALUES (%s)
        """, (usuario_id,))

        conexao.commit()

    except Exception:

        conexao.rollback()
        raise

    finally:

        conexao.close()

def buscar_por_email(email):

    conexao = conectar()
    cursor = conexao.cursor()

    cursor.execute("""
        SELECT *
        FROM usuarios
        WHERE email = %s
    """, (email,))

    usuario = cursor.fetchone()

    conexao.close()

    return usuario


def obter_usuario_por_id(usuario_id):
    conexao = conectar()
    cursor = conexao.cursor()

    cursor.execute("""
        SELECT id, nome, email, senha, tema, google_id
        FROM usuarios
        WHERE id = %s
    """, (usuario_id,))

    usuario = cursor.fetchone()

    conexao.close()

    return usuario

def obter_senha_usuario(usuario_id):

    conexao = conectar()
    cursor = conexao.cursor()

    cursor.execute("""
        SELECT senha
        FROM usuarios
        WHERE id = %s
    """, (usuario_id,))

    usuario = cursor.fetchone()

    conexao.close()

    if usuario is None:
        return None

    return usuario["senha"]

def obter_configuracoes(usuario_id):

    conexao = conectar()
    cursor = conexao.cursor()

    cursor.execute("""
        SELECT *
        FROM configuracoes_usuario
        WHERE usuario_id = %s
    """, (usuario_id,))

    configuracoes = cursor.fetchone()

    if configuracoes is None:

        cursor.execute("""
            INSERT INTO configuracoes_usuario(usuario_id)
            VALUES (%s)
        """, (usuario_id,))

        conexao.commit()

        cursor.execute("""
            SELECT *
            FROM configuracoes_usuario
            WHERE usuario_id = %s
        """, (usuario_id,))

        configuracoes = cursor.fetchone()

    conexao.close()

    return configuracoes


def atualizar_configuracoes(
    usuario_id,
    tema,
    meta_estudo,
    meta_questoes
):

    conexao = conectar()
    cursor = conexao.cursor()

    cursor.execute("""
        UPDATE configuracoes_usuario
        SET
            tema = %s,
            meta_estudo = %s,
            meta_questoes = %s
        WHERE usuario_id = %s
    """, (
        tema,
        meta_estudo,
        meta_questoes,
        usuario_id
    ))

    conexao.commit()
    conexao.close()


def atualizar_usuario(usuario_id, nome, email, *, foto=None):
    with conectar() as conexao:
        atualizado = conexao.execute("""
            UPDATE usuarios SET nome = %s, email = %s WHERE id = %s
        """, (nome, email, usuario_id)).rowcount
        if atualizado and foto is not None:
            conexao.execute("""
                INSERT INTO fotos_perfil (usuario_id, imagem)
                VALUES (%s, %s)
                ON CONFLICT (usuario_id) DO UPDATE SET imagem = EXCLUDED.imagem
            """, (usuario_id, foto))
        return bool(atualizado)


def tem_foto_perfil(usuario_id):
    with conectar() as conexao:
        return conexao.execute(
            "SELECT EXISTS (SELECT 1 FROM fotos_perfil WHERE usuario_id = %s) AS tem",
            (usuario_id,),
        ).fetchone()["tem"]


def obter_foto_perfil(usuario_id):
    with conectar() as conexao:
        foto = conexao.execute(
            "SELECT imagem FROM fotos_perfil WHERE usuario_id = %s", (usuario_id,),
        ).fetchone()
    return foto["imagem"] if foto else None


def atualizar_senha(usuario_id, senha, *, senha_esperada):
    with conectar() as conexao:
        return conexao.execute("""
            UPDATE usuarios
            SET senha = %s
            WHERE id = %s AND senha IS NOT DISTINCT FROM %s
        """, (senha, usuario_id, senha_esperada)).rowcount == 1


def salvar_tema(usuario_id, tema):

    conexao = conectar()
    cursor = conexao.cursor()

    cursor.execute("""
        UPDATE usuarios
        SET tema = %s
        WHERE id = %s
    """, (
        tema,
        usuario_id
    ))

    conexao.commit()
    conexao.close()


def salvar_metas(usuario_id, meta_estudo, meta_questoes):

    conexao = conectar()
    cursor = conexao.cursor()

    cursor.execute("""
        UPDATE configuracoes_usuario
        SET
            meta_estudo = %s,
            meta_questoes = %s
        WHERE usuario_id = %s
    """, (
        meta_estudo,
        meta_questoes,
        usuario_id
    ))

    conexao.commit()
    conexao.close()


def excluir_usuario(usuario_id):

    conexao = conectar()
    cursor = conexao.cursor()

    try:

        # Respostas das questões
        cursor.execute("""
            DELETE FROM respostas_questoes
            WHERE usuario_id = %s
        """, (usuario_id,))

        # Resultados das questões
        cursor.execute("""
            DELETE FROM resultados_questoes
            WHERE usuario_id = %s
        """, (usuario_id,))

        # Respostas das provas
        cursor.execute("""
            DELETE FROM respostas_provas
            WHERE usuario_id = %s
        """, (usuario_id,))

        # Resultados das provas
        cursor.execute("""
            DELETE FROM resultados_provas
            WHERE usuario_id = %s
        """, (usuario_id,))

        # Anotações
        cursor.execute("""
            DELETE FROM anotacoes
            WHERE usuario_id = %s
        """, (usuario_id,))

        # Estudos
        cursor.execute("""
            DELETE FROM estudos
            WHERE usuario_id = %s
        """, (usuario_id,))

        # Tarefas
        cursor.execute("""
            DELETE FROM tarefas
            WHERE usuario_id = %s
        """, (usuario_id,))

        # Configurações
        cursor.execute("""
            DELETE FROM configuracoes_usuario
            WHERE usuario_id = %s
        """, (usuario_id,))

        # Usuário
        cursor.execute("""
            DELETE FROM usuarios
            WHERE id = %s
        """, (usuario_id,))

        conexao.commit()

        return True

    except Exception:

        conexao.rollback()

        return False

    finally:

        conexao.close()

def salvar_usuario_google(nome, email, google_id):

    conexao = conectar()
    cursor = conexao.cursor()

    try:

        cursor.execute("""
            INSERT INTO usuarios(nome, email, senha, google_id)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT DO NOTHING
            RETURNING id
        """, (
            nome,
            email,
            None,
            google_id
        ))

        inserido = cursor.fetchone()
        if inserido is None:
            return None
        usuario_id = inserido["id"]

        cursor.execute("""
            INSERT INTO configuracoes_usuario(usuario_id)
            VALUES (%s)
        """, (usuario_id,))

        conexao.commit()

        return usuario_id

    except Exception:

        conexao.rollback()
        raise

    finally:

        conexao.close()

def buscar_por_google_id(google_id):

    conexao = conectar()
    cursor = conexao.cursor()

    cursor.execute("""
        SELECT *
        FROM usuarios
        WHERE google_id = %s
    """, (google_id,))

    usuario = cursor.fetchone()

    conexao.close()

    return usuario

def vincular_google(usuario_id, google_id, *, email, senha):
    with conectar() as conexao:
        registro = conexao.execute("""
            UPDATE usuarios
            SET google_id = %s
            WHERE id = %s AND email = %s AND senha = %s
                AND (google_id IS NULL OR google_id = %s)
            RETURNING id
        """, (google_id, usuario_id, email, senha, google_id)).fetchone()
    return registro is not None

def usuario_possui_senha(usuario_id):

    conexao = conectar()
    cursor = conexao.cursor()

    cursor.execute("""
        SELECT senha IS NOT NULL AS possui_senha
        FROM usuarios
        WHERE id = %s
    """, (usuario_id,))

    resultado = cursor.fetchone()

    conexao.close()

    if resultado is None:
        return False

    return resultado["possui_senha"]
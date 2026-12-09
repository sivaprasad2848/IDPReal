from scan_env import add_postgres_vars, build_env_file, scan


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_node_dotted_access_and_default(tmp_path):
    write(tmp_path, "a.js", "const p = process.env.PORT || 3000; const h = process.env.HOST;")
    found = scan(tmp_path)
    assert found["PORT"]["defaults"] == ["3000"]
    assert found["HOST"]["defaults"] == []


def test_node_bracket_and_destructuring(tmp_path):
    write(
        tmp_path,
        "a.js",
        'const s = process.env["JWT_SECRET"];\nconst { REDIS_URL, LOG_LEVEL = "info" } = process.env;\n',
    )
    found = scan(tmp_path)
    assert "JWT_SECRET" in found
    assert "REDIS_URL" in found
    assert found["LOG_LEVEL"]["defaults"] == ["info"]


def test_python_getenv_and_environ(tmp_path):
    write(
        tmp_path,
        "c.py",
        'import os\nA = os.getenv("SMTP_HOST", "localhost")\nB = os.environ.get("SMTP_PORT", "25")\nC = os.environ["STRIPE_API_KEY"]\n',
    )
    found = scan(tmp_path)
    assert found["SMTP_HOST"]["defaults"] == ["localhost"]
    assert found["SMTP_PORT"]["defaults"] == ["25"]
    assert found["STRIPE_API_KEY"]["defaults"] == []


def test_java_and_spring_placeholders(tmp_path):
    write(tmp_path, "App.java", 'String v = System.getenv("API_BASE_URL");')
    write(
        tmp_path,
        "application.properties",
        "server.port=${PORT:8080}\nspring.datasource.url=jdbc:postgresql://${DB_HOST:localhost}:5432/x\n",
    )
    found = scan(tmp_path)
    assert "API_BASE_URL" in found
    assert found["PORT"]["defaults"] == ["8080"]
    assert found["DB_HOST"]["defaults"] == ["localhost"]


def test_skips_dependency_folders(tmp_path):
    write(tmp_path, "node_modules/lib/index.js", "process.env.SHOULD_NOT_APPEAR")
    write(tmp_path, "src/app.js", "process.env.REAL_VAR")
    found = scan(tmp_path)
    assert "REAL_VAR" in found
    assert "SHOULD_NOT_APPEAR" not in found


def test_lowercase_names_are_ignored(tmp_path):
    write(tmp_path, "a.js", "process.env.debug; process.env.REAL_ONE")
    found = scan(tmp_path)
    assert "debug" not in found
    assert "REAL_ONE" in found


def test_secret_defaults_are_never_copied(tmp_path):
    write(tmp_path, "a.js", 'const s = process.env.JWT_SECRET || "dev-secret";')
    content, _ = build_env_file(scan(tmp_path))
    assert "JWT_SECRET=change_me" in content
    assert "dev-secret" not in content


def test_unknown_variable_without_default_is_empty(tmp_path):
    write(tmp_path, "a.js", "process.env.FEATURE_FLAG_URL")
    content, _ = build_env_file(scan(tmp_path))
    assert "FEATURE_FLAG_URL=\n" in content


def test_postgres_vars_added_and_consistent(tmp_path):
    write(tmp_path, "a.js", "process.env.DB_HOST; process.env.DB_USER; process.env.DB_NAME")
    found = scan(tmp_path)
    add_postgres_vars(found)
    content, values = build_env_file(found)
    assert values["POSTGRES_USER"] == values["DB_USER"]
    assert values["POSTGRES_DB"] == values["DB_NAME"]
    assert "POSTGRES_PASSWORD=change_me_local_only" in content
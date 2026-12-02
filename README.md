# Sekhmet — Rede Anônima de Apoio Emocional

Protótipo web de acolhimento entre estudantes, desenvolvido em Python com FastAPI, WebSocket e moderação auxiliar pelo Ollama (`llama3.2:3b`). A interface segue os modelos visuais enviados para o projeto: tons de verde e lilás, páginas Início/Comunidade/Sobre, chat e avatar de gato.

## O que já está implementado

- Entrada como **Estudante** ou **Ouvinte**.
- Identificador temporário aleatório (UUID); não solicita nome, e-mail ou matrícula.
- Pareamento automático em fila entre um estudante e um ouvinte disponíveis.
- Chat em tempo real por WebSocket.
- Avatar de gato para os participantes. O arquivo fornecido foi colocado nas pastas de estudante e ouvinte; neste momento é o mesmo avatar para os dois papéis, pois foi enviada apenas uma imagem.
- Moderação de mensagens: bloqueio de linguagem ofensiva e alerta separado para mensagens que indiquem possível necessidade de apoio urgente.
- No alerta de apoio, exibe CVV **188** (gratuito, 24 horas) e o chat em `https://cvv.org.br`.
- Encerramento com avaliação anônima opcional. Somente estatísticas agregadas das notas ficam na memória.
- Histórico guardado apenas na memória do processo enquanto a conversa está ativa; ao encerrar, a conversa é removida.
- Páginas responsivas: Início, Comunidade, Sobre e Chat.

## Requisitos

- Python 3.11 ou superior.
- [uv](https://docs.astral.sh/uv/).
- [Ollama](https://ollama.com/) é opcional para a aplicação iniciar; quando disponível, é usado como uma camada adicional de classificação.

## Preparar o projeto

Na pasta raiz do projeto:

```bash
uv sync
cp .env.example .env
```

O primeiro `uv sync` resolve as dependências declaradas no `pyproject.toml` e cria/atualiza o `uv.lock` para o seu ambiente.

No Windows PowerShell:

```powershell
uv sync
Copy-Item .env.example .env
```

O `.env` padrão contém:

```env
OLLAMA_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2:3b
PORT=8000
```

## Preparar a IA local (opcional)

Com o Ollama instalado e em execução:

```bash
ollama pull llama3.2:3b
```

A aplicação continua funcionando quando o Ollama estiver desligado: nesse caso, usa apenas regras locais simples. A classificação da IA pode errar e não deve ser usada para diagnosticar, punir ou decidir sozinha o que uma pessoa está sentindo. Quando `OLLAMA_URL` aponta para outro servidor, o texto da mensagem é enviado a esse servidor para classificação; use apenas uma instância sob seu controle.

## Executar

```bash
uv run uvicorn src.main:app --reload
```

Abra [http://127.0.0.1:8000](http://127.0.0.1:8000).

- `/` — Início
- `/comunidade` — Comunidade
- `/sobre` — Sobre
- `/chat` — Chat (aberto após escolher um papel)
- `/health` — Verificação da aplicação

## Como testar o pareamento

1. Abra a página em uma janela ou navegador e escolha **Estudante**.
2. Em outra janela anônima ou outro navegador, abra a página e escolha **Ouvinte**.
3. Quando as duas sessões estiverem disponíveis, o sistema as conecta automaticamente.
4. Envie mensagens dos dois lados, teste o bloqueio de linguagem ofensiva e confira o alerta de apoio.
5. Encerre a conversa e confira que o histórico deixa de existir.

Para testar o fluxo de pareamento no mesmo computador, use duas janelas separadas. Cada sessão recebe um identificador diferente.

## Privacidade e limites deste MVP

- Não são solicitados dados pessoais identificáveis. Ainda assim, não compartilhe nome, endereço, telefone ou outras informações pessoais na conversa. A hospedagem pode processar dados técnicos de conexão, como endereço IP, portanto o termo “anônimo” não significa anonimato absoluto perante a infraestrutura.
- As mensagens não são gravadas em banco de dados ou arquivo; ficam na memória do servidor somente durante a conversa.
- Ao encerrar ou perder a conexão do navegador, o histórico é apagado da memória. Se o processo do servidor parar, as sessões ativas também deixam de existir; ao atualizar a página depois de uma desconexão, inicie uma nova sessão.
- As avaliações são guardadas somente como contagem e média em memória, sem vínculo com um identificador.
- O protótipo usa um único processo e armazenamento em memória. Para escalar para vários servidores, seria necessário um mecanismo compartilhado de sessões e filas, com uma política de retenção igualmente temporária.
- A disponibilidade contínua (24 horas) depende de hospedagem sempre ativa e de ouvintes disponíveis; executar o projeto localmente não garante atendimento permanente.
- O diagrama conceitual menciona Firebase e Cloudflare Pages. Nesta versão, o Firebase ainda não está conectado: a memória do servidor foi escolhida porque o enunciado do hackathon aceita armazenamento em memória e exige apagar o histórico ao encerrar. A interface é servida pelo próprio FastAPI; publicar o frontend no Cloudflare Pages e manter o backend FastAPI em outro serviço exige configurar os endereços da API, CORS e WebSocket.
- O filtro local usa regras simples. O Ollama é uma camada auxiliar, não um detector infalível; mensagens podem ser classificadas incorretamente.
- Em produção, publique o backend atrás de HTTPS/WSS e defina controles adicionais de segurança, monitoramento, disponibilidade e proteção de dados. Cloudflare Pages pode hospedar o frontend estático, mas o servidor FastAPI precisa de hospedagem própria.
- O Sekhmet é um protótipo de acolhimento entre pares; não substitui atendimento psicológico, profissional ou de emergência.

## Estrutura

```text
.
├── .env.example
├── .gitignore
├── .python-version
├── pyproject.toml
├── README.md
└── src/
    ├── __init__.py
    ├── main.py
    ├── classes.py
    ├── rede_de_apoio/
    │   ├── __init__.py
    │   ├── moderation.py
    │   └── session_manager.py
    ├── public/
    │   └── static/
    │       ├── home.js
    │       ├── chat.js
    │       ├── style.css
    │       └── images/
    │           ├── sekhmet-mark.svg
    │           ├── gato-avatar.webp
    │           └── fotos-perfil/
    │               ├── estudante/gato.webp
    │               └── ouvinte/gato.webp
    └── templates/
        ├── index.html
        ├── chat.html
        ├── comunidade.html
        └── sobre.html
```

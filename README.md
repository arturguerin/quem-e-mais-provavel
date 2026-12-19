# Quem é mais provável?

Modelo de jogo multiplayer para festas e reuniões entre amigos. Funciona no navegador, com telão, QR Code, perfis individuais e ranking de votos.

O repositório contém apenas dados de exemplo. Cada organizador configura seus próprios participantes, perguntas, imagens e senha.

## Como jogar

1. Os participantes acessam o endereço da partida, informam a senha e escolhem seu perfil.
2. Cada pessoa confirma a identidade. É possível trocar de perfil antes de confirmar.
3. O apresentador inicia as rodadas no telão. Os jogadores votam uma vez por pergunta.
4. O telão revela quem recebeu mais votos, mostra o ranking acumulado e avança para a próxima pergunta.

Quando a lista de perguntas está vazia, o jogo abre uma etapa em que cada participante pode enviar de uma a três perguntas.

## Personalizar

Copie `config.example.json` para `config.json`. Edite os nomes e as perguntas já prontas. Mantenha os nomes únicos. Remova as perguntas de exemplo ou deixe a lista vazia para coletar perguntas no evento.

Opcionalmente crie uma pasta `fotos/`, coloque nela as fotos autorizadas e adicione o campo `foto` a cada participante. Por exemplo, use `"foto": "fotos/pessoa-1.jpg"`. Na ausência de imagem, o aplicativo mostra um avatar com as iniciais.

O aplicativo gera uma senha e uma chave de apresentador automaticamente. Se quiser definir a senha, use a variável de ambiente `CONFRA_PASSWORD` ou a propriedade `senha` no arquivo local `config.json`. Os links e a senha são impressos no terminal ao iniciar.

## Executar em um computador

Tenha Python 3.12 instalado. No terminal, abra a pasta do projeto e execute:

```sh
python -m pip install -r requirements.txt
python jogo.py
```

Abra o endereço do apresentador impresso no terminal. Os participantes devem estar na mesma rede e usar o endereço de entrada compartilhado pelo QR Code. Mantenha o computador ligado durante o jogo.

## Executar na internet com GitHub Codespaces

1. Use uma cópia própria do projeto. Se for incluir dados reais no GitHub, mantenha essa cópia em um repositório privado.
2. No GitHub, abra **Code → Codespaces → Create codespace**.
3. No terminal do Codespace, copie e edite a configuração e execute `python jogo.py` (as dependências são instaladas na preparação do ambiente).
4. Na aba **Ports**, encaminhe a porta **8765**. Em **Port Visibility**, selecione **Public** para que os convidados possam acessar a tela de entrada com a senha do jogo.
5. Abra o link do apresentador impresso no terminal e compartilhe somente o link dos participantes.

O serviço roda enquanto o Codespace estiver ativo e usa a franquia de hospedagem do GitHub. Encerre o Codespace quando acabar o evento.

Documentação do [GitHub Codespaces](https://docs.github.com/en/codespaces/developing-in-a-codespace/creating-a-codespace-for-a-repository) e do [encaminhamento de portas](https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace).

## Reiniciar o jogo

Pare o servidor com Ctrl+C. Execute `python jogo.py --new-game` para apagar as perguntas coletadas, os votos e as escolhas de perfil da partida local e carregar a lista de perguntas da configuração atual. Execute `python jogo.py` novamente e use os novos links impressos.

Para liberar apenas as escolhas de perfil durante a coleta, use `python jogo.py --reset-identities` com o servidor parado.

As configurações pessoais, fotos e estado da partida estão ignorados pelo Git.

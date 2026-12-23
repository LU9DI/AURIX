# Spec AURIX Forensic Lab (modulo futuro independente — docs only)
Pre-condicao dura: R99 nao-sintetico aprovado. Sem isso, nenhum codigo.
## Escopo
Engenharia reversa defensiva/autorizada: software legado proprio/autorizado,
protocolos, CTFs. Fora: alvo de terceiro sem autorizacao documentada.
## Ferramentas (headless, versoes fixadas)
Ghidra headless, radare2, objdump, tshark. Saida vira candidato, nao fato:
recibo evidence_manifest/v1 + negative knowledge estrutural obrigatorios.
## Sandbox obrigatoria
Sem rede, sem credenciais, filesystem somente leitura exceto area de trabalho,
limites duros de CPU/RAM/tempo por execucao, fail-closed ao estourar.
Artefato analisado nunca executado fora da sandbox; hash registrado antes/depois.

## Sandbox real de SO (invariante)
Worktree, branch, venv ou diretorio separado NAO sao sandbox. Exigido isolamento
de sistema operacional: namespace/container/VM descartavel, sem rede (namespace
de rede vazio ou firewall deny-all), sem credenciais/host mounts, filesystem
somente leitura exceto area de trabalho descartavel, seccomp/AppArmor ou
equivalente quando disponivel, limites duros CPU/RAM/tempo/PIDs via cgroups ou
equivalente, fail-closed: sem sandbox de SO disponivel, nao executa.

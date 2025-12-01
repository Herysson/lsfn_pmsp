# LS-VNO-PMSP – Busca Local Exaustiva para Máquinas Paralelas

Este repositório contém uma implementação em Python de uma **Busca Local Exaustiva (Best-Improvement)** para resolver o problema de **Agendamento em Máquinas Paralelas com tempos de setup dependentes da sequência e tempos de liberação (ready times)**. 

As instâncias utilizadas podem ser obtidas em:

> [https://github.com/Herysson/pmsp-instance-generator](https://github.com/Herysson/pmsp-instance-generator)
> (arquivo `instancias.zip`)

O foco deste algoritmo é o **makespan**: ele tenta reorganizar os jobs entre as máquinas até que não exista mais nenhuma movimentação simples que reduza o tempo de término da última máquina.

---

## 1. Visão geral do problema (PMSP)

De forma simplificada, o problema é:

* Temos **vários jobs** (tarefas) que precisam ser processados.
* Temos **várias máquinas paralelas** (idênticas).
* Cada job:

  * tem um **tempo de processamento**;
  * tem um **tempo de liberação** (*ready time*), antes do qual ele não pode começar;
  * ao trocar de um job para outro na mesma máquina, existe um **tempo de setup** que depende da sequência (quem vem antes de quem).

Objetivo:

> Distribuir e ordenar os jobs nas máquinas de forma a **minimizar o makespan**, isto é, o tempo em que o último job termina.

---

## 2. Estrutura geral do algoritmo LS-VNO

O arquivo principal é o `ls_pmsp_VNO.py`. 

O fluxo é:

1. **Leitura da instância** (JSON)
   Função: `carregar_instancia_de_json(...)`

   * Lê o arquivo `.json` da instância.
   * Constrói:

     * `config`: informações gerais (número de máquinas, número de jobs, código do cenário etc.),
     * `processing_times`: tempos de processamento por job,
     * `release_dates`: tempos de liberação por job,
     * `setup_matrix_dict`: matriz de setup entre jobs, transformada em dicionário.
   * Também cria uma linha `'0'` na matriz de setup (setup do “estado inicial” para o primeiro job), usada em outros contextos, mas **a busca local não paga setup no primeiro job**. 

2. **Construção de solução inicial com FFD**
   Função: `solve_with_ffd(...)`

   * Usa uma heurística parecida com **First Fit Decreasing (FFD)**:

     * ordena os jobs por tempo de processamento (decrescente),
     * vai atribuindo cada job à máquina onde ele causa o **menor aumento** de tempo (considerando processamento, setup e ready time),
     * gera um dicionário:
       `machines = { id_maquina: [job1, job2, ...] }`. 

3. **Melhoria por Busca Local Exaustiva (LS-VNO)**
   Função: `local_search(...)`

   * Recebe a solução inicial (do FFD) e tenta melhorá-la exaustivamente:

     * Avalia **todas** as movimentações de três tipos de vizinhança:

       1. Transferência de job entre máquinas;
       2. Troca de jobs entre duas máquinas diferentes;
       3. Troca de posição de jobs **dentro** de uma mesma máquina.
     * Sempre escolhe o **melhor vizinho** (best-improvement).
     * Repete o processo até não existir vizinho melhor → pára em um **ótimo local**.

4. **Cálculo do limite inferior (DDLB)**
   Função: `calcular_ddlb(...)`

   * Calcula um **lower bound (DDLB)** compatível com o mesmo modelo de tempo usado na busca local:

     * jobs de 1 a `n_jobs`,
     * sem teardown final,
     * setups apenas entre jobs reais,
     * caminho crítico baseado em `ready_time + processing_time`. 

5. **Relatório final e gravação em CSV**
   Função: `run_scenario_from_file(...)`

   * Executa FFD + LS-VNO + DDLB.
   * Imprime:

     * solução inicial,
     * solução final,
     * makespan, DDLB, razão MS/DDLB, número de iterações, tempo de execução.
   * Salva um resumo em `lsVNO_pmsp.csv`. 

---

## 3. Funções principais explicadas (em linguagem simples)

### 3.1. Cálculo do tempo de uma sequência (`calculate_sequence_time`)

```python
def calculate_sequence_time(sequence, processing_times, setup_matrix, release_dates):
    ...
```

Essa função calcula **quanto tempo uma máquina leva** para executar uma sequência de jobs.

Regras usadas:

* Se a máquina ainda está ocupada ou o job ainda não foi liberado, o job só pode começar no **máximo** entre:

  * o tempo atual da máquina,
  * o `ready_time` daquele job.
* O **primeiro job da máquina não paga setup** (não há job anterior).
* Do segundo job em diante:

  * paga o setup `setup_matrix[last_task][task_id]`.
* Para cada job:

  * `completion_time = start_time + setup_time + processing_time`.

Pseudo-código:

```text
completion_time = 0
last_task = nenhum

se sequência vazia:
    retorna 0

para cada job na sequência:
    start_time = max(completion_time, ready_time[job])

    se é o primeiro job:
        setup_time = 0
    senão:
        setup_time = setup(last_task, job)

    completion_time = start_time + setup_time + processing_time[job]
    last_task = job

retornar completion_time
```

É essa função que define o **tempo de cada máquina** e, portanto, o **makespan** da solução. 

---

### 3.2. Solução inicial com FFD (`solve_with_ffd`)

```python
def solve_with_ffd(config, processing_times, setup_matrix, release_dates):
    ...
```

Ideia:

1. Pega todos os jobs.
2. Ordena em ordem **decrescente** de tempo de processamento (jobs mais “pesados” primeiro).
3. Para cada job, testa colocá-lo em **cada máquina**:

   * monta uma sequência temporária `machines[machine_id] + [job]`,
   * calcula o tempo dessa sequência com `calculate_sequence_time`,
   * anota o tempo que cada máquina teria se recebesse esse job.
4. Escolhe a máquina que ficaria com **menor tempo** e aloca o job nela.

Resultado:

````python
machines = {
    1: [jobs da máquina 1],
    2: [jobs da máquina 2],
    ...
}
``` :contentReference[oaicite:8]{index=8}  

Essa é a solução inicial que será **refinada pela busca local**.

---

### 3.3. Busca Local Exaustiva (`local_search`)

```python
def local_search(initial_sequences, config, processing_times, setup_matrix, release_dates):
    ...
````

Esta é a parte **LS-VNO**: uma busca local de **melhor vizinho com vizinhança completa**.

#### 3.3.1. Inicialização

* `current_solution` = solução inicial (dicionário máquina → lista de jobs).
* `machine_ids` = lista de IDs das máquinas: `[1, 2, ..., n_maquinas]`.
* Calcula `machine_times[m_id]` usando `calculate_sequence_time`.
* `current_makespan = max(machine_times.values())`.

````text
current_solution = initial_sequences
machine_times[m_id] = tempo da máquina m_id
current_makespan = maior tempo entre as máquinas
iteration = 0
``` :contentReference[oaicite:9]{index=9}  

#### 3.3.2. Loop da busca local

A busca local repete:

1. `iteration += 1`
2. Zera o melhor vizinho da iteração:
   - `best_neighbor_solution = None`
   - `best_neighbor_makespan = current_makespan`
3. Explora **três vizinhanças** diferentes:

##### Vizinhança 1 – Transferência de job (entre máquinas)

Para cada par de máquinas `(m_from, m_to)`:

- Tenta **remover** um job de `m_from` e **adicionar** esse job ao final de `m_to`.
- Ou seja, para cada índice `i` da sequência de `m_from`:
  1. `neighbor = deepcopy(current_solution)`
  2. `task_to_move = neighbor[m_from].pop(i)`
  3. `neighbor[m_to].append(task_to_move)`
  4. Recalcula todos os tempos e o novo makespan da solução vizinha:
     - `neighbor_times[m_id] = calculate_sequence_time(...)`
     - `neighbor_makespan = max(neighbor_times.values())`
  5. Se `neighbor_makespan` for **menor** que `best_neighbor_makespan`, atualiza `best_neighbor_solution`.   

##### Vizinhança 2 – Troca de jobs entre máquinas (inter-máquinas)

Para cada par de máquinas `(m1_id, m2_id)`:

- Para cada posição `i` em `m1` e `j` em `m2`:
  1. `neighbor = deepcopy(current_solution)`
  2. troca `neighbor[m1_id][i]` com `neighbor[m2_id][j]`
  3. recalcula o tempo de todas as máquinas e o makespan da solução vizinha
  4. se o makespan for melhor, atualiza o melhor vizinho.   

##### Vizinhança 3 – Troca de jobs dentro da mesma máquina (intra-máquina)

Para cada máquina `m_id`:

- Se ela tem pelo menos 2 jobs (`seq_len >= 2`):
  - para cada par `i < j` de posições na sequência:
    1. `neighbor = deepcopy(current_solution)`
    2. troca `neighbor[m_id][i]` com `neighbor[m_id][j]`
    3. recalcula tempos e makespan
    4. se for melhor, guarda como melhor vizinho.   

#### 3.3.3. Critério de parada

Depois de testar **todas** as vizinhanças:

- Se **nenhuma** vizinha melhor foi encontrada (`best_neighbor_solution is None`):
  - imprime:
    ```text
    => Ótimo local encontrado. Nenhuma melhoria adicional.
    ```
  - sai do laço `while` e retorna a solução atual.
- Se encontrou melhor vizinho:
  - atualiza:
    - `current_solution = best_neighbor_solution`
    - `current_makespan = best_neighbor_makespan`
  - imprime:
    ```text
    => Iteração k: Melhoria encontrada! Novo Makespan: XXXX (Ganho: YY)
    ```

Por fim, retorna:

```python
return current_solution, current_makespan, iteration
``` :contentReference[oaicite:13]{index=13}  

---

### 3.4. Cálculo do DDLB (`calcular_ddlb`)

```python
def calcular_ddlb(config, processing_times, setup_matrix, ready_times):
    ...
````

Resumo da ideia:

* Trabalha só com jobs reais (`1..n_jobs`).
* Ajusta um limite inferior (DDLB) considerando:

  * **carga de trabalho mínima** (tempo de processamento + setups mínimos distribuídos em `n_maquinas`),
  * **caminho crítico mínimo**: algo como `max(r_i + p_i)` com ajustes de setup mínimos.
* Garante compatibilidade com o mesmo modelo de makespan usado em `calculate_sequence_time` (sem teardown e sem setup no primeiro job). 

Na saída principal, o script mostra:

* `Makespan Final (MS)`
* `Limite Inferior (DDLB)`
* `Razão MS/DDLB`

para que você possa avaliar a qualidade relativa da solução.

---

## 4. Saída do programa e métricas

A função `run_scenario_from_file(file_path)` organiza a execução completa:

1. Carrega os dados da instância.
2. Gera solução inicial com FFD.
3. Aplica a busca local LS-VNO.
4. Calcula o DDLB.
5. Imprime um resumo:

```text
==================================================
RESULTADO FINAL PARA XXXXXXX
==================================================
--- Solução Após Busca Local ---
Máquina 1: Seq=[...], Tempo=....
Máquina 2: Seq=[...], Tempo=....
...

--- Métricas de Avaliação ---
Makespan Final (MS): ....
Limite Inferior (DDLB): ....
Razão MS/DDLB: ....
Melhoria de Makespan sobre a solução inicial: ....
Quantidade de iterações realizadas: ....
Tempo de execução da busca local: .... ms
```

6. Salva um registro em CSV:

```python
lsVNO_pmsp.csv
```

contendo, para cada instância:

* código do cenário,
* caminho do arquivo,
* makespan final,
* DDLB,
* razão MS/DDLB,
* melhoria em relação à solução inicial,
* número de iterações da busca local,
* tempo de execução (ms). 

---

## 5. Como usar o código

### 5.1. Pré-requisitos

* **Python 3.8+** (recomendado 3.10 ou superior).
* Sistema operacional:

  * qualquer (Windows, Linux, macOS) para executar o `.py`;
  * o `.bat` (por exemplo, `run_solver_LS_VNO.bat`) será específico para **Windows**.

Bibliotecas usadas (todas da **biblioteca padrão** do Python):

* `json`, `copy`, `time`, `argparse`, `os`, `csv`. 

Não é necessário instalar pacotes via `pip`.

---

### 5.2. Organização de pastas sugerida

```text
.
├── ls_pmsp_VNO.py        # Implementação da busca local exaustiva LS-VNO
├── run_solver_LS_VNO.bat # (opcional) Script em lote para rodar múltiplos cenários
├── lsVNO_pmsp.csv        # Arquivo CSV com resultados agregados
├── resultados_LS_VNO.txt # (opcional) Saída de exemplo de múltiplas execuções
└── instancias/           # Pasta com instâncias extraídas de instancias.zip
    ├── HHHHHHH/
    │   ├── HHHHHHH_1.json
    │   ├── HHHHHHH_2.json
    │   └── ...
    ├── HHHHHHL/
    │   ├── HHHHHHL_1.json
    │   └── ...
    └── ...
```

---

### 5.3. Obtendo as instâncias

1. Acesse o repositório:
   [https://github.com/Herysson/pmsp-instance-generator](https://github.com/Herysson/pmsp-instance-generator)
2. Baixe o arquivo `instancias.zip`.
3. Extraia o conteúdo na pasta `instancias/`.
4. Use os arquivos `.json` diretamente como entrada para o `ls_pmsp_VNO.py`. 

---

### 5.4. Executando um único cenário

No terminal, dentro da pasta do projeto:

```bash
python ls_pmsp_VNO.py instancias/HHHHHHH/HHHHHHH_1.json
```

Em Windows:

```bash
python ls_pmsp_VNO.py instancias\HHHHHHH\HHHHHHH_1.json
```

O programa:

* monta a solução inicial (FFD),
* aplica a busca local LS-VNO,
* calcula o DDLB,
* mostra o relatório no console,
* atualiza o arquivo `lsVNO_pmsp.csv`.

---

### 5.5. Executando vários cenários com `.bat`

Você pode criar um arquivo `run_solver_LS_VNO.bat` para automatizar vários testes, por exemplo:

```bat
@echo off
echo Rodando LS-VNO em várias instâncias...

python ls_pmsp_VNO.py instancias\HHHHHHH\HHHHHHH_1.json
python ls_pmsp_VNO.py instancias\HHHHHHH\HHHHHHH_2.json
python ls_pmsp_VNO.py instancias\HHHHHHHL\HHHHHHHL_1.json

echo Concluído.
pause
```

Se quiser, pode redirecionar a saída para um arquivo de log:

```bat
python ls_pmsp_VNO.py instancias\HHHHHHH\HHHHHHH_1.json >> resultados_LS_VNO.txt
```

---

## 6. Reprodutibilidade

Diferente do GA, esta busca local **não usa aleatoriedade** dentro da função `local_search`: 

* A solução inicial gerada pelo FFD é determinística (ordenação fixa por tempo de processamento).
* As vizinhanças são exploradas em uma ordem fixa (laços for aninhados).

Portanto, para uma mesma instância:

> Rodar o LS-VNO duas vezes gera exatamente o mesmo resultado
> (makespan, solução final, número de iterações, etc.).

Isso facilita comparar algoritmos e produzir resultados estáveis em artigos e relatórios.

---

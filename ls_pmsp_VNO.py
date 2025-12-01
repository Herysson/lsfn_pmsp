import copy
import json
import argparse
import time
import os
import csv


# --- 1. CARREGAMENTO E PREPARAÇÃO DOS DADOS ---

def carregar_instancia_de_json(caminho_arquivo):
    """
    Lê um arquivo de instância .json, converte as estruturas de dados e
    prepara os dados para o algoritmo, incluindo a criação da linha '0' da matriz de setup.
    """
    with open(caminho_arquivo, 'r') as f:
        dados = json.load(f)

    config = dados['configuracao']
    n_jobs = config['n_jobs']

    # Converte listas para dicionários com chaves de 1 a N_JOBS
    processing_times = {i + 1: val for i, val in enumerate(dados['tempos_processamento'])}
    release_dates = {i + 1: val for i, val in enumerate(dados['ready_times'])}
    
    # Converte a matriz (lista de listas) para um dicionário aninhado com chaves inteiras
    setup_matrix_dict = {}
    matriz_lista = dados['matriz_setup']
    for i in range(n_jobs):
        setup_matrix_dict[i + 1] = {}
        for j in range(n_jobs):
            valor = matriz_lista[i][j] if matriz_lista[i][j] is not None else 0
            setup_matrix_dict[i + 1][j + 1] = valor

    # Cria a linha '0' da matriz de setup (setup do estado inicial para a primeira tarefa)
    setup_matrix_dict['0'] = {}
    for j in range(1, n_jobs + 1):
        # O setup inicial para 'j' é o maior tempo de setup de qualquer outra tarefa para 'j'
        max_setup_to_j = 0
        for i in range(1, n_jobs + 1):
            if i == j: continue
            max_setup_to_j = max(max_setup_to_j, setup_matrix_dict[i][j])
        setup_matrix_dict['0'][j] = max_setup_to_j

    return config, processing_times, setup_matrix_dict, release_dates

# --- 2. FUNÇÕES DO ALGORITMO ---
def calculate_sequence_time(sequence, processing_times, setup_matrix, release_dates):
    """Calcula o tempo total de conclusão para uma dada sequência de tarefas em uma máquina
       NO MESMO MODELO DO GA: sem setup inicial de '0'."""
    completion_time = 0
    last_task = None  # nenhuma tarefa antes do primeiro job

    if not sequence:
        return 0
    
    for task_id in sequence:
        start_time = max(completion_time, release_dates[task_id])
        
        if last_task is None:
            # Primeiro job da máquina: não paga setup
            setup_time = 0
        else:
            # Demais jobs: pagam setup entre tarefas reais
            setup_time = setup_matrix[last_task][task_id]
        
        proc_time = processing_times[task_id]
        completion_time = start_time + setup_time + proc_time
        last_task = task_id
        
    return completion_time

def solve_with_ffd(config, processing_times, setup_matrix, release_dates):
    """Gera uma solução inicial usando uma abordagem baseada em First Fit Decreasing (FFD)."""
    n_machines = config['n_maquinas']
    sorted_tasks = sorted(processing_times.keys(), key=lambda task: processing_times[task], reverse=True)
    
    machines = {m_id: [] for m_id in range(1, n_machines + 1)}
    
    for task_id in sorted_tasks:
        potential_times = {}
        for machine_id in machines:
            temp_sequence = machines[machine_id] + [task_id]
            potential_times[machine_id] = calculate_sequence_time(temp_sequence, processing_times, setup_matrix, release_dates)
        
        best_machine = min(potential_times, key=potential_times.get)
        machines[best_machine].append(task_id)
        
    return machines

def local_search(initial_sequences, config, processing_times, setup_matrix, release_dates):
    """Aplica a busca local (melhor vizinho) para tentar melhorar uma solução inicial."""
    current_solution = initial_sequences
    n_machines = config['n_maquinas']
    machine_ids = list(range(1, n_machines + 1))
    
    machine_times = {m_id: calculate_sequence_time(seq, processing_times, setup_matrix, release_dates) for m_id, seq in current_solution.items()}
    current_makespan = max(machine_times.values()) if machine_times else 0
    
    iteration = 0
    while True:
        iteration += 1
        best_neighbor_solution = None
        best_neighbor_makespan = current_makespan

        # (A lógica de busca nas vizinhanças 1, 2 e 3 permanece a mesma)
        # Vizinhança 1: Transferência
        for m_from in machine_ids:
            for m_to in machine_ids:
                if m_from == m_to: continue
                for i in range(len(current_solution[m_from])):
                    neighbor = copy.deepcopy(current_solution)
                    task_to_move = neighbor[m_from].pop(i)
                    neighbor[m_to].append(task_to_move)
                    neighbor_times = {m_id: calculate_sequence_time(seq, processing_times, setup_matrix, release_dates) for m_id, seq in neighbor.items()}
                    neighbor_makespan = max(neighbor_times.values())
                    if neighbor_makespan < best_neighbor_makespan:
                        best_neighbor_makespan = neighbor_makespan
                        best_neighbor_solution = neighbor
        
        # Vizinhança 2: Troca Inter-Máquinas
        for m1_idx in range(n_machines):
            for m2_idx in range(m1_idx + 1, n_machines):
                m1_id, m2_id = machine_ids[m1_idx], machine_ids[m2_idx]
                for i in range(len(current_solution[m1_id])):
                    for j in range(len(current_solution[m2_id])):
                        neighbor = copy.deepcopy(current_solution)
                        neighbor[m1_id][i], neighbor[m2_id][j] = neighbor[m2_id][j], neighbor[m1_id][i]
                        neighbor_times = {m_id: calculate_sequence_time(seq, processing_times, setup_matrix, release_dates) for m_id, seq in neighbor.items()}
                        neighbor_makespan = max(neighbor_times.values())
                        if neighbor_makespan < best_neighbor_makespan:
                            best_neighbor_makespan = neighbor_makespan
                            best_neighbor_solution = neighbor

        # Vizinhança 3: Troca Intra-Máquina
        for m_id in machine_ids:
            seq_len = len(current_solution[m_id])
            if seq_len < 2: continue
            for i in range(seq_len):
                for j in range(i + 1, seq_len):
                    neighbor = copy.deepcopy(current_solution)
                    neighbor[m_id][i], neighbor[m_id][j] = neighbor[m_id][j], neighbor[m_id][i]
                    neighbor_times = {m_id: calculate_sequence_time(seq, processing_times, setup_matrix, release_dates) for m_id, seq in neighbor.items()}
                    neighbor_makespan = max(neighbor_times.values())
                    if neighbor_makespan < best_neighbor_makespan:
                        best_neighbor_makespan = neighbor_makespan
                        best_neighbor_solution = neighbor
        
        # Lógica de atualização modificada
        if best_neighbor_solution is None:
            print("=> Ótimo local encontrado. Nenhuma melhoria adicional.")
            break
        else:
            makespan_anterior = current_makespan
            current_solution = best_neighbor_solution
            current_makespan = best_neighbor_makespan
            melhoria_iteracao = makespan_anterior - current_makespan
            
            # NOVO PRINT DE ITERAÇÃO
            print(f"=> Iteração {iteration}: Melhoria encontrada! Novo Makespan: {current_makespan:.2f} (Ganho: {melhoria_iteracao:.2f})")

    # NOVO RETORNO: Agora retorna o número de iterações também
    return current_solution, current_makespan, iteration


def calcular_ddlb(config, processing_times, setup_matrix, ready_times):
    """
    Calcula o DDLB em um modelo compatível com o ls_pmsp.py:
    - jobs indexados de 1..n_jobs (dicionários)
    - NÃO considera teardown (job fictício n+1)
    - caminho crítico = max_i (r_i + p_i)
    """
    n_jobs = config['n_jobs']
    n_machines = config['n_maquinas']

    # Conjunto de IDs de jobs reais (ignorando a linha '0' da matriz de setup)
    job_ids = list(range(1, n_jobs + 1))

    # 1) δ_i = menor setup saindo de i (para outros jobs reais)
    deltas = {}
    for i in job_ids:
        min_setup_i = min(
            setup_matrix[i][j]
            for j in job_ids
            if j != i
        )
        deltas[i] = min_setup_i

    # 2) soma dos p_i e δ_i
    soma_p = sum(processing_times[i] for i in job_ids)
    soma_deltas = sum(deltas[i] for i in job_ids)

    # 3) setup total mínimo (tirando os m maiores δ_i, que podem ser "não pagos"
    #    pelos últimos jobs de cada máquina)
    deltas_ordenados = sorted(deltas.values(), reverse=True)
    soma_maiores = sum(deltas_ordenados[:n_machines])
    setup_total_minimo = soma_deltas - soma_maiores

    limite_carga_trabalho = (soma_p + setup_total_minimo) / n_machines

    # 4) Limite de caminho crítico *sem* δ_i
    limite_caminho_critico = 0.0
    for i in job_ids:
        caminho_i = ready_times[i] + processing_times[i]  # r_i + p_i
        if caminho_i > limite_caminho_critico:
            limite_caminho_critico = caminho_i

    ddlb = max(limite_carga_trabalho, limite_caminho_critico)
    return ddlb

# --- 6. SALVA RESULTADO CSV ---
def format_decimal(valor: float, casas: int = 2) -> str:
            """
            Formata um número com 'casas' decimais usando vírgula como separador.
            Ex: 1234.567 -> "1234,57"
            """
            return f"{valor:.{casas}f}".replace('.', ',')

def salvar_resultado_csv(
    csv_file: str,
    scenario_code: str,
    instance_path: str,
    ms_final: float,
    ddlb: float,
    razao_ms_ddlb: float,
    melhoria_ms: float,
    q_iteracoes: int,
    tempo_ga_ms: float,
):
    file_exists = os.path.isfile(csv_file)

    with open(csv_file, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=';')  # ; como separador de campos (padrão PT-BR)

        if not file_exists:
            writer.writerow([
                "cenario",
                "arquivo_instancia",
                "makespan_final",
                "ddlb",
                "razao_ms_ddlb",
                "melhoria_ms",
                "iteracoes",
                "tempo_ga_ms",
            ])

        writer.writerow([
            scenario_code,
            instance_path,
            format_decimal(ms_final, 2),
            format_decimal(ddlb, 2),
            format_decimal(razao_ms_ddlb, 4),
            format_decimal(melhoria_ms, 2),
            q_iteracoes,
            format_decimal(tempo_ga_ms, 2),
        ])

# --- 3. ORQUESTRAÇÃO E EXECUÇÃO PRINCIPAL ---
def run_scenario_from_file(file_path):
    """Orquestra o processo: carregar, resolver e exibir resultados para um arquivo."""
    print("="*50)
    print(f"EXECUTANDO CENÁRIO DO ARQUIVO: {file_path}")
    print("="*50)
    
    try:
        config, proc_times, setup_mat, release_dts = carregar_instancia_de_json(file_path)
    except FileNotFoundError:
        print(f"ERRO: O arquivo '{file_path}' não foi encontrado.")
        return
    except Exception as e:
        print(f"ERRO ao carregar ou processar o arquivo: {e}")
        return

    # Gerar Solução Inicial
    print("\n[FASE 1: GERANDO SOLUÇÃO INICIAL COM FFD]")
    initial_solution = solve_with_ffd(config, proc_times, setup_mat, release_dts)
    initial_times = {m_id: calculate_sequence_time(seq, proc_times, setup_mat, release_dts) for m_id, seq in initial_solution.items()}
    makespan_initial = max(initial_times.values()) if initial_times else 0
    
    print("\n--- Solução Inicial Encontrada ---")
    for m_id, seq in initial_solution.items():
        print(f"Máquina {m_id}: Seq={seq}, Tempo={initial_times[m_id]:.0f}")
    print(f"Makespan Inicial: {makespan_initial:.2f}")

    # Aplicar Busca Local
    print("\n[FASE 2: APLICANDO BUSCA LOCAL PARA MELHORIA]")

    #Contagem de tempo
    start_time = time.time()
    # ATUALIZAÇÃO: Captura o número de iterações retornado pela função
    final_solution, final_makespan, total_iteracoes = local_search(initial_solution, config, proc_times, setup_mat, release_dts)
    
    #Final da contagem de tempo.
    end_time = time.time()
    tempo_busca_local = end_time - start_time

    # Calcular DDLB
    ddlb = calcular_ddlb(config, proc_times, setup_mat, release_dts)
    ratio_ms_ddlb = final_makespan / ddlb if ddlb > 0 else 0
    
    # Exibir Resultado Final
    final_times = {m_id: calculate_sequence_time(seq, proc_times, setup_mat, release_dts) for m_id, seq in final_solution.items()}
    
    print("\n" + "="*50)
    print(f"RESULTADO FINAL PARA {config.get('codigo_cenario', 'Cenário Desconhecido')}")
    print("="*50)
    print("--- Solução Após Busca Local ---")
    for m_id, seq in final_solution.items():
        print(f"Máquina {m_id}: Seq={seq}, Tempo={final_times[m_id]:.0f}")
    
    # BLOCO DE MÉTRICAS ATUALIZADO
    print("\n--- Métricas de Avaliação ---")
    print(f"Makespan Final (MS): {final_makespan:.2f}")
    print(f"Limite Inferior (DDLB): {ddlb:.2f}")
    print(f"Razão MS/DDLB: {ratio_ms_ddlb:.4f}")
    print(f"Melhoria de Makespan sobre a solução inicial: {makespan_initial - final_makespan:.2f}")
    print(f"Quantidade de iterações realizadas: {total_iteracoes}")
    print(f"Tempo de execução da busca local: {tempo_busca_local*1000:.2f} ms")
    print("\n")

    scenario_code = config.get('codigo_cenario', 'Cenário Desconhecido')
    melhoria_ms = makespan_initial - final_makespan

    # --- Salvar resultados em CSV ---
    salvar_resultado_csv(
        csv_file="lsVNO_pmsp.csv",
        scenario_code= scenario_code,
        instance_path=file_path,
        ms_final=final_makespan,
        ddlb=ddlb,
        razao_ms_ddlb=ratio_ms_ddlb,
        melhoria_ms=melhoria_ms,
        q_iteracoes=total_iteracoes,
        tempo_ga_ms=tempo_busca_local*1000.0,
    )

if __name__ == "__main__":
    # Configura o parser de argumentos para receber o caminho do arquivo
    parser = argparse.ArgumentParser(description="Resolve o Problema de Agendamento a partir de um arquivo de instância JSON.")
    
    # Define "caminho_arquivo" como um argumento posicional obrigatório
    parser.add_argument("caminho_arquivo", type=str, help="O caminho para o arquivo .json da instância do problema.")
    
    # Lê os argumentos fornecidos na linha de comando
    args = parser.parse_args()
    
    # Chama a função principal passando o caminho do arquivo lido
    run_scenario_from_file(args.caminho_arquivo)
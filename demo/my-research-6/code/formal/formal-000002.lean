/-!
  Lemma 3.2 (stmt:000165) — k-正则图在 2k > n 时的邻点交集与三角形存在性

  Self-contained Lean 4.7 file: NO imports at all (this run's toolchain self-check
  step 5 gave NO Mathlib reading => per L policy we do NOT `import Mathlib`).

  Encoding (definition-level, no strengthening of hypotheses):
    * vertices: x < n (l32verts n = [n-1, ..., 1, 0]), so G has exactly n vertices;
    * simple graph: adj : Nat -> Nat -> Bool, symmetric and irreflexive on {x | x < n};
    * k-regular: for all x < n, #{y < n | adj x y = true} = k (counted by l32cnt);
    * N(x): the points y < n with adj x y = true;
    * cardinality: l32cnt p (l32verts n).

  Map to statements.proof_text (stmt:000165, proof_no 1):
    step 1 <-> premises and notation (V, N(x), x notin N(x), k-regularity);
    step 2 <-> adjacent case: |N(u)|=|N(v)|=k, inclusion-exclusion gives
              |N(u) cap N(v)| >= 2k - n >= 1, and a common neighbour w exists
              (triangle uvw containing edge uv);
    step 3 <-> non-adjacent case: N(u), N(v) subset V minus {u,v}, |V minus {u,v}| = n-2,
              hence |N(u) cap N(v)| >= 2k - n + 2 >= 3.
-/

-- step 1

/-- The vertex list [n-1, ..., 1, 0]: exactly the natural numbers < n. -/
def l32verts : Nat → List Nat
  | 0 => []
  | n + 1 => n :: l32verts n

theorem l32_length_verts : ∀ n : Nat, (l32verts n).length = n
  | 0 => rfl
  | n + 1 => by
      have ih := l32_length_verts n
      simp [l32verts, ih]

theorem l32_mem_verts : ∀ {n x : Nat}, x ∈ l32verts n ↔ x < n
  | 0, x => by simp [l32verts]
  | n + 1, x => by
      have ih := l32_mem_verts (n := n) (x := x)
      change x ∈ n :: l32verts n ↔ x < n + 1
      rw [List.mem_cons, ih]
      constructor
      · intro h
        cases h with
        | inl he => omega
        | inr hl => omega
      · intro h
        by_cases hx : x < n
        · exact Or.inr hx
        · exact Or.inl (by omega)

/-- l32cnt p l counts the entries of l satisfying the Bool predicate p. -/
def l32cnt (p : Nat → Bool) : List Nat → Nat
  | [] => 0
  | a :: t => (if p a then 1 else 0) + l32cnt p t

theorem l32_and_left (a b : Bool) : (a && b) = true → a = true := by
  cases a <;> cases b <;> simp

theorem l32_and_right (a b : Bool) : (a && b) = true → b = true := by
  cases a <;> cases b <;> simp

theorem l32_cnt_le_length (p : Nat → Bool) : ∀ l : List Nat, l32cnt p l ≤ l.length
  | [] => by simp [l32cnt]
  | a :: t => by
      have ih := l32_cnt_le_length p t
      have hlen : (a :: t).length = t.length + 1 := rfl
      simp only [l32cnt, hlen]
      cases hpa : p a <;> simp <;> omega

theorem l32_bool_ie (b c : Bool) :
    (if b then 1 else 0) + (if c then 1 else 0)
      = (if (b && c) then 1 else 0) + (if (b || c) then 1 else 0) := by
  cases b <;> cases c <;> rfl

theorem l32_cnt_ie (p q : Nat → Bool) : ∀ l : List Nat,
    l32cnt (fun y => p y && q y) l + l32cnt (fun y => p y || q y) l
      = l32cnt p l + l32cnt q l
  | [] => by simp [l32cnt]
  | a :: t => by
      have ih := l32_cnt_ie p q t
      have hp := l32_bool_ie (p a) (q a)
      show (if p a && q a then 1 else 0) + l32cnt (fun y => p y && q y) t
            + ((if p a || q a then 1 else 0) + l32cnt (fun y => p y || q y) t)
          = (if p a then 1 else 0) + l32cnt p t
            + ((if q a then 1 else 0) + l32cnt q t)
      omega

theorem l32_cnt_pos (p : Nat → Bool) : ∀ l : List Nat,
    0 < l32cnt p l → ∃ a, a ∈ l ∧ p a = true
  | [], h => absurd h (by simp [l32cnt])
  | a :: t, h => by
      simp only [l32cnt] at h
      by_cases hpa : p a = true
      · exact ⟨a, by simp, hpa⟩
      · have hf : p a = false := by
          cases hh : p a
          · rfl
          · exact absurd hh hpa
        simp [hf] at h
        obtain ⟨w, hw, hpw⟩ := l32_cnt_pos p t h
        exact ⟨w, by simp [hw], hpw⟩

theorem l32_cnt_one (p : Nat → Bool) : ∀ l : List Nat, ∀ a : Nat,
    a ∈ l → p a = false → l32cnt p l + 1 ≤ l.length
  | [], a, hmem, _ => absurd hmem (by simp)
  | c :: t, a, hmem, hpa => by
      have hlen : (c :: t).length = t.length + 1 := rfl
      simp only [l32cnt]
      rw [hlen]
      rw [List.mem_cons] at hmem
      cases hmem with
      | inl he =>
          have hpc : p c = false := by rw [← he]; exact hpa
          rw [hpc]
          simp
          have h := l32_cnt_le_length p t
          omega
      | inr ht =>
          have ih := l32_cnt_one p t a ht hpa
          cases hpc : p c <;> simp <;> omega

theorem l32_cnt_two (p : Nat → Bool) : ∀ l : List Nat, ∀ a b : Nat,
    a ≠ b → a ∈ l → b ∈ l → p a = false → p b = false →
      l32cnt p l + 2 ≤ l.length
  | [], a, b, _, hma, _, _, _ => absurd hma (by simp)
  | c :: t, a, b, hab, hma, hmb, hpa, hpb => by
      have hlen : (c :: t).length = t.length + 1 := rfl
      simp only [l32cnt]
      rw [hlen]
      rw [List.mem_cons] at hma hmb
      cases hma with
      | inl hea =>
          have hpc : p c = false := by rw [← hea]; exact hpa
          have hbt : b ∈ t := by
            cases hmb with
            | inl heb => exact absurd (hea.trans heb.symm) hab
            | inr h => exact h
          have h := l32_cnt_one p t b hbt hpb
          rw [hpc]
          simp
          omega
      | inr hat =>
          cases hmb with
          | inl heb =>
              have hpc : p c = false := by rw [← heb]; exact hpb
              have h := l32_cnt_one p t a hat hpa
              rw [hpc]
              simp
              omega
          | inr hbt =>
              have ih := l32_cnt_two p t a b hab hat hbt hpa hpb
              cases hpc : p c <;> simp <;> omega

-- assume (ii) 的两个顶点 u, v 互异（u ≠ v）：原文「任意两个不相邻顶点」隐含互异；若不互异则结论不成立（K4: n=4,k=3 时 2k−n+2=4 > |N(u)∩N(u)|=3），按 L 政策显式补为假设，交回 B 复核

theorem lemma_3_2
    (n k : Nat) (adj : Nat → Nat → Bool)
    (_hk : 0 < k)
    (hsym : ∀ x y, x < n → y < n → adj x y = adj y x)
    (hirr : ∀ x, x < n → adj x x = false)
    (hreg : ∀ x, x < n → l32cnt (fun y => adj x y) (l32verts n) = k)
    (hkn : 2 * k > n) :
    (∀ u v, u < n → v < n → adj u v = true →
        (2 * k - n ≥ 1 ∧
          l32cnt (fun y => adj u y && adj v y) (l32verts n) ≥ 2 * k - n ∧
          ∃ w, w < n ∧ adj u w = true ∧ adj v w = true ∧ w ≠ u ∧ w ≠ v ∧ u ≠ v)) ∧
    (∀ u v, u < n → v < n → u ≠ v → adj u v = false →
        (∀ y, y < n → adj u y = true → y ≠ u ∧ y ≠ v) ∧
        (∀ y, y < n → adj v y = true → y ≠ u ∧ y ≠ v) ∧
        l32cnt (fun y => adj u y && adj v y) (l32verts n) ≥ 2 * k - n + 2 ∧
        2 * k - n + 2 ≥ 3) := by
  constructor
  · intro u v hu hv huv
    -- step 2
    have hregu : l32cnt (fun y => adj u y) (l32verts n) = k := hreg u hu
    have hregv : l32cnt (fun y => adj v y) (l32verts n) = k := hreg v hv
    have hunion : l32cnt (fun y => adj u y && adj v y) (l32verts n)
        + l32cnt (fun y => adj u y || adj v y) (l32verts n)
        = l32cnt (fun y => adj u y) (l32verts n)
          + l32cnt (fun y => adj v y) (l32verts n) :=
        l32_cnt_ie (fun y => adj u y) (fun y => adj v y) (l32verts n)
    have hle0 : l32cnt (fun y => adj u y || adj v y) (l32verts n) ≤ (l32verts n).length :=
        l32_cnt_le_length (fun y => adj u y || adj v y) (l32verts n)
    have hlen : (l32verts n).length = n := l32_length_verts n
    have hge1 : 2 * k - n ≥ 1 := by omega
    have hmain : l32cnt (fun y => adj u y && adj v y) (l32verts n) ≥ 2 * k - n := by omega
    have hpos : 0 < l32cnt (fun y => adj u y && adj v y) (l32verts n) := by omega
    obtain ⟨w, hwmem, hwand⟩ :=
        l32_cnt_pos (fun y => adj u y && adj v y) (l32verts n) hpos
    have hwlt : w < n := l32_mem_verts.mp hwmem
    have hwand' : (adj u w && adj v w) = true := hwand
    have hadjuw : adj u w = true := l32_and_left (adj u w) (adj v w) hwand'
    have hadjvw : adj v w = true := l32_and_right (adj u w) (adj v w) hwand'
    have hwne_u : w ≠ u := by
      intro heq
      have h1 : adj u w = true := hadjuw
      rw [heq] at h1
      rw [hirr u hu] at h1
      exact absurd h1 (by decide)
    have hwne_v : w ≠ v := by
      intro heq
      have h1 : adj v w = true := hadjvw
      rw [heq] at h1
      rw [hirr v hv] at h1
      exact absurd h1 (by decide)
    have huvne : u ≠ v := by
      intro heq
      have h1 : adj u v = true := huv
      rw [heq] at h1
      rw [hirr v hv] at h1
      exact absurd h1 (by decide)
    exact ⟨hge1, hmain, ⟨w, hwlt, hadjuw, hadjvw, hwne_u, hwne_v, huvne⟩⟩
  · intro u v hu hv huv hnon
    -- step 3
    have hregu : l32cnt (fun y => adj u y) (l32verts n) = k := hreg u hu
    have hregv : l32cnt (fun y => adj v y) (l32verts n) = k := hreg v hv
    have hunion : l32cnt (fun y => adj u y && adj v y) (l32verts n)
        + l32cnt (fun y => adj u y || adj v y) (l32verts n)
        = l32cnt (fun y => adj u y) (l32verts n)
          + l32cnt (fun y => adj v y) (l32verts n) :=
        l32_cnt_ie (fun y => adj u y) (fun y => adj v y) (l32verts n)
    have hsubu : ∀ y, y < n → adj u y = true → y ≠ u ∧ y ≠ v := by
      intro y hy hadj
      constructor
      · intro heq
        have h1 : adj u y = true := hadj
        rw [heq] at h1
        rw [hirr u hu] at h1
        exact absurd h1 (by decide)
      · intro heq
        have h1 : adj u y = true := hadj
        rw [heq] at h1
        rw [hnon] at h1
        exact absurd h1 (by decide)
    have hsubv : ∀ y, y < n → adj v y = true → y ≠ u ∧ y ≠ v := by
      intro y hy hadj
      constructor
      · intro heq
        have h1 : adj v y = true := hadj
        rw [heq] at h1
        rw [hsym v u hv hu] at h1
        rw [hnon] at h1
        exact absurd h1 (by decide)
      · intro heq
        have h1 : adj v y = true := hadj
        rw [heq] at h1
        rw [hirr v hv] at h1
        exact absurd h1 (by decide)
    have hu_mem : u ∈ l32verts n := l32_mem_verts.mpr hu
    have hv_mem : v ∈ l32verts n := l32_mem_verts.mpr hv
    have hvu : adj v u = false := by
      rw [hsym v u hv hu]
      exact hnon
    have hfu : (fun y => adj u y || adj v y) u = false := by
      show (adj u u || adj v u) = false
      rw [hirr u hu, hvu]
      rfl
    have hfv : (fun y => adj u y || adj v y) v = false := by
      show (adj u v || adj v v) = false
      rw [hnon, hirr v hv]
      rfl
    have htwo : l32cnt (fun y => adj u y || adj v y) (l32verts n) + 2 ≤ n := by
      have h := l32_cnt_two (fun y => adj u y || adj v y) (l32verts n) u v huv hu_mem hv_mem hfu hfv
      have hl := l32_length_verts n
      omega
    have hmain : l32cnt (fun y => adj u y && adj v y) (l32verts n) ≥ 2 * k - n + 2 := by omega
    have h3 : 2 * k - n + 2 ≥ 3 := by omega
    exact ⟨hsubu, hsubv, hmain, h3⟩

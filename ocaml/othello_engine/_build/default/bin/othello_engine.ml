type state = {
  black : int64;
  white : int64;
  to_move : int; (* 1 for black, -1 for white *)
}

let full_mask = Int64.minus_one
let file_a = 0x0101010101010101L
let file_h = 0x8080808080808080L
let not_file_a = Int64.logxor full_mask file_a
let not_file_h = Int64.logxor full_mask file_h

let corners =
  Int64.logor
    (Int64.logor 1L (Int64.shift_left 1L 7))
    (Int64.logor (Int64.shift_left 1L 56) (Int64.shift_left 1L 63))

let edges_all =
  Int64.logor
    (Int64.logor 0xFFL 0xFF00000000000000L)
    (Int64.logor file_a file_h)

let edges = Int64.logand edges_all (Int64.logxor full_mask corners)

let shift_e bb = Int64.shift_left (Int64.logand bb not_file_h) 1
let shift_w bb = Int64.shift_right_logical (Int64.logand bb not_file_a) 1
let shift_n bb = Int64.shift_left bb 8
let shift_s bb = Int64.shift_right_logical bb 8
let shift_ne bb = Int64.shift_left (Int64.logand bb not_file_h) 9
let shift_nw bb = Int64.shift_left (Int64.logand bb not_file_a) 7
let shift_se bb = Int64.shift_right_logical (Int64.logand bb not_file_h) 7
let shift_sw bb = Int64.shift_right_logical (Int64.logand bb not_file_a) 9

let gen_legal_moves player opp =
  let empty = Int64.logxor full_mask (Int64.logor player opp) in
  let dir_moves shift =
    let t0 = Int64.logand (shift player) opp in
    let t1 = Int64.logor t0 (Int64.logand (shift t0) opp) in
    let t2 = Int64.logor t1 (Int64.logand (shift t1) opp) in
    let t3 = Int64.logor t2 (Int64.logand (shift t2) opp) in
    let t4 = Int64.logor t3 (Int64.logand (shift t3) opp) in
    let t5 = Int64.logor t4 (Int64.logand (shift t4) opp) in
    Int64.logand (shift t5) empty
  in
  let m =
    Int64.logor
      (Int64.logor (dir_moves shift_e) (dir_moves shift_w))
      (Int64.logor (dir_moves shift_n) (dir_moves shift_s))
  in
  let m2 =
    Int64.logor
      (Int64.logor (dir_moves shift_ne) (dir_moves shift_nw))
      (Int64.logor (dir_moves shift_se) (dir_moves shift_sw))
  in
  Int64.logor m m2

let calc_flips move_bit player opp =
  let scan shift =
    let rec loop x captured =
      if x = 0L then 0L
      else if Int64.logand x opp = 0L then 0L
      else
        let captured = Int64.logor captured x in
        let x = shift x in
        if x <> 0L && Int64.logand x player <> 0L then captured
        else loop x captured
    in
    let x = shift move_bit in
    loop x 0L
  in
  Int64.logor
    (Int64.logor
       (Int64.logor (scan shift_e) (scan shift_w))
       (Int64.logor (scan shift_n) (scan shift_s)))
    (Int64.logor
       (Int64.logor (scan shift_ne) (scan shift_nw))
       (Int64.logor (scan shift_se) (scan shift_sw)))

let popcount64 x =
  let open Int64 in
  let x = sub x (logand (shift_right_logical x 1) 0x5555555555555555L) in
  let x =
    add (logand x 0x3333333333333333L)
      (logand (shift_right_logical x 2) 0x3333333333333333L)
  in
  let x = logand (add x (shift_right_logical x 4)) 0x0F0F0F0F0F0F0F0FL in
  let x = add x (shift_right_logical x 8) in
  let x = add x (shift_right_logical x 16) in
  let x = add x (shift_right_logical x 32) in
  to_int (logand x 0x7fL)

let lsb bb = Int64.logand bb (Int64.neg bb)

let choose_random_bit rng bb =
  let count = popcount64 bb in
  let k = Random.State.int rng count in
  let x = ref bb in
  for _ = 1 to k do
    let bit = lsb !x in
    x := Int64.logxor !x bit
  done;
  lsb !x

let count_discs s = (popcount64 s.black, popcount64 s.white)

let legal_moves s =
  if s.to_move = 1 then gen_legal_moves s.black s.white else gen_legal_moves s.white s.black

let is_terminal s =
  let occ = Int64.logor s.black s.white in
  if occ = full_mask then true
  else
    let moves = legal_moves s in
    if moves <> 0L then false
    else
      let other = { s with to_move = -s.to_move } in
      legal_moves other = 0L

let winner s =
  let b, w = count_discs s in
  if b > w then 1 else if w > b then -1 else 0

let apply_move s move_bit =
  let to_move = s.to_move in
  let player, opp = if to_move = 1 then (s.black, s.white) else (s.white, s.black) in
  let flips = calc_flips move_bit player opp in
  let player2 = Int64.logxor (Int64.logor player move_bit) flips in
  let opp2 = Int64.logxor opp flips in
  if to_move = 1 then { black = player2; white = opp2; to_move = -1 }
  else { black = opp2; white = player2; to_move = 1 }

let apply_action s action =
  if action = -1 then { s with to_move = -s.to_move }
  else apply_move s (Int64.shift_left 1L action)

let legal_actions s =
  if is_terminal s then []
  else
    let moves = legal_moves s in
    if moves = 0L then [ -1 ]
    else
      let acc = ref [] in
      for i = 0 to 63 do
        let bit = Int64.shift_left 1L i in
        if Int64.logand moves bit <> 0L then acc := i :: !acc
      done;
      List.rev !acc

type node = {
  state : state;
  parent : int option;
  children : (int, int) Hashtbl.t; (* action -> child index *)
  untried : int array;
  mutable untried_len : int;
  mutable n : int;
  mutable w : float;
}

let create_node st parent =
  let acts = legal_actions st in
  let arr = Array.of_list acts in
  {
    state = st;
    parent;
    children = Hashtbl.create 16;
    untried = arr;
    untried_len = Array.length arr;
    n = 0;
    w = 0.0;
  }

let pick_untried rng node =
  let len = node.untried_len in
  if len <= 0 then failwith "no untried";
  let idx = Random.State.int rng len in
  let action = node.untried.(idx) in
  node.untried.(idx) <- node.untried.(len - 1);
  node.untried_len <- len - 1;
  action

let uct_select_child ~c nodes node =
  let log_n = log (float_of_int node.n) in
  let best_score = ref neg_infinity in
  let best_child = ref (-1) in
  Hashtbl.iter
    (fun _action child_idx ->
      let child = Dynarray.get nodes child_idx in
      let q = child.w /. float_of_int child.n in
      let u = c *. sqrt (log_n /. float_of_int child.n) in
      let s = q +. u in
      if s > !best_score then (
        best_score := s;
        best_child := child_idx))
    node.children;
  !best_child

let rollout rng rollout_policy st0 =
  let st = ref st0 in
  let passes = ref 0 in
  while not (is_terminal !st) do
    let moves = legal_moves !st in
    if moves = 0L then (
      passes := !passes + 1;
      st := { !st with to_move = -(!st).to_move })
    else (
      passes := 0;
      let pick_from =
        if rollout_policy = "bias" then
          let cm = Int64.logand moves corners in
          if cm <> 0L then cm
          else
            let em = Int64.logand moves edges in
            if em <> 0L then em else moves
        else moves
      in
      let bit = choose_random_bit rng pick_from in
      st := apply_move !st bit)
  done;
  winner !st

let reward winner node_to_move =
  if winner = 0 then 0.5 else if winner = -node_to_move then 1.0 else 0.0

let mcts_search ~time_limit_s ~iter_limit ~c ~seed ~rollout_policy st0 =
  if is_terminal st0 then invalid_arg "terminal";
  let root_actions = legal_actions st0 in
  if root_actions = [ -1 ] then (-1, 0, None)
  else
    let rng = Random.State.make [| seed |] in
    let nodes : node Dynarray.t = Dynarray.create () in
    let root_idx = Dynarray.length nodes in
    Dynarray.add_last nodes (create_node st0 None);

    let max_iters, deadline =
      if iter_limit > 0 then (iter_limit, None) else (max_int, Some (Unix.gettimeofday () +. time_limit_s))
    in

    let iters = ref 0 in
    let check_interval = 64 in

    let should_stop () =
      match deadline with
      | None -> false
      | Some dl -> Unix.gettimeofday () >= dl
    in

    while !iters < max_iters do
      if deadline <> None && !iters > 0 && !iters mod check_interval = 0 && should_stop () then iters := max_iters;
      if !iters >= max_iters then ()
      else (
        iters := !iters + 1;
        let node_idx = ref root_idx in
        (* Selection *)
        while
          (let node = Dynarray.get nodes !node_idx in
           (not (is_terminal node.state)) && node.untried_len = 0 && Hashtbl.length node.children > 0)
        do
          let node = Dynarray.get nodes !node_idx in
          node_idx := uct_select_child ~c nodes node
        done;

        (* Expansion *)
        let node = Dynarray.get nodes !node_idx in
        if (not (is_terminal node.state)) && node.untried_len > 0 then (
          let action = pick_untried rng node in
          let child_state = apply_action node.state action in
          let child_idx = Dynarray.length nodes in
          Dynarray.add_last nodes (create_node child_state (Some !node_idx));
          Hashtbl.add node.children action child_idx;
          node_idx := child_idx);

        (* Simulation *)
        let leaf = Dynarray.get nodes !node_idx in
        let win = if is_terminal leaf.state then winner leaf.state else rollout rng rollout_policy leaf.state in

        (* Backprop *)
        let cur = ref (Some !node_idx) in
        while !cur <> None do
          match !cur with
          | None -> ()
          | Some idx ->
              let n = Dynarray.get nodes idx in
              n.n <- n.n + 1;
              n.w <- n.w +. reward win n.state.to_move;
              cur := n.parent
        done)
    done;

    let root = Dynarray.get nodes root_idx in
    if Hashtbl.length root.children = 0 then (List.hd root_actions, root.n, None)
    else
      let best_action = ref (List.hd root_actions) in
      let best_visits = ref (-1) in
      let best_q = ref 0.0 in
      Hashtbl.iter
        (fun action child_idx ->
          let child = Dynarray.get nodes child_idx in
          if child.n > !best_visits then (
            best_visits := child.n;
            best_action := action;
            best_q := child.w /. float_of_int child.n))
        root.children;
      (!best_action, root.n, Some (!best_q, !best_visits))

let black_s = ref ""
let white_s = ref ""
let to_move = ref 1
let time_limit_s = ref 0.5
let iter_limit = ref 0
let c = ref 1.4
let seed = ref 0
let rollout_policy = ref "random"

let speclist =
  [
    ("--black", Arg.Set_string black_s, "Black bitboard as hex (0x...)");
    ("--white", Arg.Set_string white_s, "White bitboard as hex (0x...)");
    ("--to-move", Arg.Set_int to_move, "Side to move (1 black, -1 white)");
    ("--time", Arg.Set_float time_limit_s, "Time limit seconds (ignored if --iter > 0)");
    ("--iter", Arg.Set_int iter_limit, "Iteration limit (if > 0)");
    ("--c", Arg.Set_float c, "UCT exploration constant");
    ("--seed", Arg.Set_int seed, "RNG seed");
    ("--rollout", Arg.Set_string rollout_policy, "random|bias");
  ]

let () =
  Arg.parse speclist (fun _ -> ()) "othello_engine";
  if !black_s = "" || !white_s = "" then (
    prerr_endline "Missing --black/--white";
    exit 2);
  let st =
    {
      black = Int64.of_string !black_s;
      white = Int64.of_string !white_s;
      to_move = !to_move;
    }
  in
  let action, sims, stat =
    mcts_search ~time_limit_s:!time_limit_s ~iter_limit:!iter_limit ~c:!c ~seed:!seed
      ~rollout_policy:!rollout_policy st
  in
  match stat with
  | None -> Printf.printf "{\"action\":%d,\"sims\":%d}\n%!" action sims
  | Some (q, visits) ->
      Printf.printf
        "{\"action\":%d,\"sims\":%d,\"stat\":{\"q\":%.12g,\"visits\":%d}}\n%!" action sims q visits


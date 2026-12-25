/*  Pin planner as a constraint problem, solved with CLP(FD).

    The facts file holds only integers:

      problem(Requests, Peripherals).
      priority(I).  requests that care where they land, and so choose their pins first
      request(I, MustPins, Alternatives).
        alternative = alt(Claim, Ordered, Slots, Dmas)
        slot        = list of c(Pin, Signal, Peripheral, Remap, Line)
        dma         = dma(Key, Channels)

    Each slot takes one candidate. Over the whole design pins, signals, EXTI lines and DMA channels are used
    once, a peripheral has one remap setting, and an instance claimed by one request is not claimed again.
    Candidates come in order of preference, so the first solution is the preferred one and is always the same.
*/
:- use_module(library(clpfd)).
:- use_module(library(apply)).
:- use_module(library(lists)).
:- use_module(library(time)).
:- dynamic priority/1.

%!  main is det.
%   Load the facts named on the command line and print a plan, or the first request that does not fit.
main :-
    current_prolog_flag(argv, [File]),
    consult(File),
    problem(N, Peripherals),
    (   solve(N, Peripherals, Plan)
    ->  report(Plan)
    ;   first_failure(N, Peripherals, K, Plan),
        format("failed\t~d~n", [K]),
        report(Plan)
    ).

%!  first_failure(+N, +Peripherals, -K, -Plan) is det.
%   K is the first request that cannot be added; Plan solves the requests before it.
first_failure(N, Peripherals, K, Plan) :-
    between(1, N, K),
    \+ solve(K, Peripherals, _),
    !,
    Before is K - 1,
    solve(Before, Peripherals, Plan).

%!  solve(+N, +Peripherals, -Plan) is semidet.
%   Place requests 1..N.
solve(N, Peripherals, plan(Places, Dmas)) :-
    length(Remaps, Peripherals),
    Remaps ins 0..1000,
    numlist_or_empty(N, Indices),
    foldl(add_request(Remaps), Indices, state([], [], [], []), state(_, Places, Dmas, _)),
    pairs_values(Dmas, Channels),
    partition(preferred, Places, First, Rest),
    append(First, Rest, InTurn),
    maplist(choice, InTurn, Choices),
    append([Choices, Channels, Remaps], Variables),
    label(Variables).

numlist_or_empty(0, []) :- !.
numlist_or_empty(N, List) :- numlist(1, N, List).

preferred(place(I, _, _, _, _, _, _, _)) :- priority(I).

choice(place(_, _, _, C, _, _, _, _), C).
pin(place(_, _, _, _, P, _, _, _), P).
signal(place(_, _, _, _, _, S, _, _), S).
line(place(_, _, _, _, _, _, L, _), L).

%!  add_request(+Remaps, +I, +State0, -State) is nondet.
%   Pick an alternative of request I and post its constraints on top of the earlier ones.
add_request(Remaps, I, state(Claims0, Places0, Dmas0, Pooled0), state(Claims, Places, Dmas, Pooled)) :-
    request(I, Must, Alternatives),
    member(alt(Claim, Ordered, Slots, Wanted), Alternatives),
    claim(Claim, Claims0, Claims),
    nth1(A, Alternatives, alt(Claim, Ordered, Slots, Wanted)),
    foldl(add_slot(Remaps, I, A), Slots, New, 1, _),
    ordered(Ordered, New),
    maplist(pin, New, NewPins),
    maplist(used(NewPins), Must),
    % a counted pool may not borrow from a peripheral that some request owns outright
    (   Ordered =:= 1
    ->  maplist(peripheral, New, Borrowed), append(Pooled0, Borrowed, Pooled)
    ;   Pooled = Pooled0
    ),
    maplist(not_claimed(Claims), Pooled),
    append(Places0, New, Places),
    foldl(add_dma, Wanted, Dmas0, Dmas),
    distinct(Places, Dmas).

peripheral(place(_, _, _, _, _, _, _, P), P).

not_claimed(Claims, Peripheral) :- maplist(#\=(Peripheral), Claims).

claim(0, Claims, Claims) :- !.
claim(C, Claims, [C|Claims]) :- \+ memberchk(C, Claims).

add_slot(Remaps, I, A, Candidates, place(I, A, S, C, Pin, Signal, Line, Peripheral), S, Next) :-
    Next is S + 1,
    findall([K, P, Sig, Per, L], nth0(K, Candidates, c(P, Sig, Per, _, L)), Rows),
    tuples_in([[C, Pin, Signal, Peripheral, Line]], Rows),
    foldl(remap(Remaps, C), Candidates, 0, _).

%!  remap(+Remaps, ?Choice, +Candidate, +K0, -K) is det.
%   Taking a candidate that needs a remap setting fixes that setting for its peripheral.
remap(Remaps, Choice, c(_, _, Peripheral, Remap, _), K0, K) :-
    K is K0 + 1,
    (   Remap > 0
    ->  nth1(Peripheral, Remaps, Setting),
        Choice #= K0 #==> Setting #= Remap
    ;   true
    ).

%!  ordered(+Ordered, +Places) is det.
%   Interchangeable slots (GPIOs, ADC inputs) share their candidates and take them in rising order, so
%   permutations are not searched and the most preferred pins win.
ordered(0, _) :- !.
ordered(1, Places) :-
    maplist(choice, Places, Choices),
    chain(Choices, #<).

used(Pins, Pin) :- member(Pin, Pins).

add_dma(dma(Key, Channels), Dmas, Dmas) :-
    memberchk(Key-Channel, Dmas),
    !,
    member(Channel, Channels).
add_dma(dma(Key, Channels), Dmas0, [Key-Channel|Dmas0]) :-
    atoms_to_domain(Channels, Domain),
    Channel in Domain.

atoms_to_domain([C], C) :- !.
atoms_to_domain([C|Cs], C \/ Domain) :- atoms_to_domain(Cs, Domain).

distinct(Places, Dmas) :-
    maplist(pin, Places, Pins),
    maplist(signal, Places, Signals),
    maplist(line, Places, Lines),
    pairs_values(Dmas, Channels),
    all_distinct(Pins),
    all_distinct(Signals),
    all_distinct(Lines),
    all_distinct(Channels).

report(plan(Places, Dmas)) :-
    forall(member(place(I, A, S, C, _, _, _, _), Places),
           format("place\t~d\t~d\t~d\t~d~n", [I, A, S, C])),
    forall(member(Key-Channel, Dmas),
           format("dma\t~d\t~d~n", [Key, Channel])).

:- initialization((catch(call_with_time_limit(60, main), Error, (print_message(error, Error), halt(2))),
                   halt(0)), main).

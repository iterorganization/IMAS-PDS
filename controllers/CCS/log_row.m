function log_row(t, u)
% Appends one line [t, u] to simulink_log.csv in the run directory (the header is written by the init).
% t is the Simulink time, which starts at 0: adding t_start (init) gives the plasma time. Also keeps the logged Z_ref
% (column zref_col, init) as the base variable psc_zpl_ref for the stop-on-loss guard of muscle_nice2control.m.
persistent t_start zref_col
if isempty(t_start)
    t_start = evalin('base', 't_start');
    zref_col = evalin('base', 'zref_col');
end
assignin('base', 'psc_zpl_ref', u(zref_col));   % Z reference of this tick (the PSC output with the MCLS wrapper): read by muscle_nice2control.m at the next tick
f = fopen(fullfile(getenv('RUN_DIR'), 'simulink_log.csv'), 'a');
if f < 0, return; end
fprintf(f, '%.6f', t + t_start);
fprintf(f, ',%.9g', u(:));
fprintf(f, '\n');
fclose(f);
end

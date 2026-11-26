function [Icspf,Ivs3,Ipl,zdot] = controller_input_preprocess(coil_currents,ip,zdot,t)
% Plant measurements -> controller inputs, in the PCS frame (Ip > 0): currents and Ip times ip_sign = sign(Ip_IMAS),
% the only IMAS -> PCS conversion of the measured currents (fluxes: muscle_nice2control.m; commands back:
% controller_output_preprocess.m):
% - Icspf: the 11 CS/PF circuit currents, CS1 = mean of CS1U and CS1L;
% - Ivs3:  the VS3 circuit current, (I_VS3U - I_VS3L)/2 (anti-series pair). It decreases with the PCS-frame command
%          V3cmd > 0, so the VS law's -KIVS3*Ivs3 term (FC016 KIVS3 > 0) acts as vertical-position feedback; the opposite
%          orientation is vertically unstable (linear model +4.8 1/s, gap case lost in 1.2 s;
%          VS investigation of 2026-11-24/25, runs and linear checks in /scratch/users/schneim/claude_tmp/vsinv);
% - Ipl:   the plasma current;
% - zdot:  current-centre vertical velocity, with optional noise (zdot_disturbance) and
%          low-pass filter 1/(tau s + 1) (zdot_filter); both are settings read by the init. Then times
%          vs_kz_scaling(mcls_mode) (init, mcls_log_row.m): zdot feeds only VS, where it enters as KZ*Ipl_scale*zdot.

persistent last_t last_zdot_in last_zdot
tau = 0.0075;       % [s] filter time constant

coil_currents = coil_currents(:);
ip_sign = evalin('base','ip_sign');
Icspf = ip_sign * [coil_currents(1:2); (coil_currents(3) + coil_currents(4))/2; coil_currents(5:12)];
Ivs3 = ip_sign * (coil_currents(13) - coil_currents(14))/2;
Ipl = ip_sign * ip;

if abs(ip) <= 100
    error('controller_input_preprocess: plasma current is almost 0');
end

% zdot: unchanged at the first call; held when the time does not advance;
% otherwise noise, then the filter discretized (Tustin) at the actual time step
if isempty(last_t)
    zdot_in = zdot;
elseif t <= last_t
    zdot_in = last_zdot_in;
    zdot = last_zdot;
else
    dt = t - last_t;
    zdot_in = zdot;
    if evalin('base','zdot_disturbance')
        zdot_in = zdot_in + 0.6*sqrt(3)*(2*rand - 1)*sqrt(0.0005/dt);   % rms 0.6 m/s at dt = 0.5 ms
    end
    if evalin('base','zdot_filter')
        a = (2*tau - dt)/(2*tau + dt);
        b = dt/(2*tau + dt);
        zdot = a*last_zdot + b*(zdot_in + last_zdot_in);
    else
        zdot = zdot_in;
    end
end
last_t = t;
last_zdot_in = zdot_in;
last_zdot = zdot;
zdot = evalin('base','vs_kz_scaling(mcls_mode)') * zdot;
end

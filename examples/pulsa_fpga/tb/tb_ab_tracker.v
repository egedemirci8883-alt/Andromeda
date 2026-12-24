`timescale 1ns/1ps
module tb_ab_tracker;
    reg clk = 0, rst = 1, valid_in = 0, init_track = 0;
    reg signed [15:0] meas_x = 0, meas_y = 0;
    reg [7:0] alpha_q8 = 8'd128, beta_q8 = 8'd64;
    wire valid_out;
    wire signed [15:0] est_x, est_y, vel_x, vel_y;
    integer pass_cnt = 0, fail_cnt = 0, k;
    reg signed [31:0] px, py, rx, ry, nx, ny, nvx, nvy, ex, ey, vx, vy;

    ab_tracker dut(.clk(clk), .rst(rst), .valid_in(valid_in), .init_track(init_track), .meas_x(meas_x), .meas_y(meas_y),
                   .alpha_q8(alpha_q8), .beta_q8(beta_q8), .valid_out(valid_out), .est_x(est_x), .est_y(est_y), .vel_x(vel_x), .vel_y(vel_y));
    always #5 clk = ~clk;

    task chk(input cond, input [255:0] msg);
        if (cond) pass_cnt = pass_cnt + 1;
        else begin fail_cnt = fail_cnt + 1; $display("FAIL ab_tracker: %0s ex=%0d ey=%0d vx=%0d vy=%0d", msg, est_x, est_y, vel_x, vel_y); end
    endtask

    initial begin
        @(negedge clk); rst = 1; @(posedge clk); #1;
        chk(valid_out === 1'b0 && est_x === 0 && est_y === 0 && vel_x === 0 && vel_y === 0, "reset");
        @(negedge clk); rst = 0; valid_in = 1; init_track = 1; meas_x = 16'sd100; meas_y = -16'sd200;
        @(posedge clk); #1;
        chk(valid_out === 1'b1 && est_x === 16'sd100 && est_y === -16'sd200 && vel_x === 0 && vel_y === 0, "init");

        ex = 100; ey = -200; vx = 0; vy = 0;
        for (k = 1; k <= 20; k = k + 1) begin
            @(negedge clk);
            init_track = 0;
            meas_x = 100 + k * 40;
            meas_y = -200 - k * 30;
            px = ex + vx; py = ey + vy;
            rx = meas_x - px; ry = meas_y - py;
            nx = px + ((rx * 32'sd128) >>> 8);
            ny = py + ((ry * 32'sd128) >>> 8);
            nvx = vx + ((rx * 32'sd64) >>> 8);
            nvy = vy + ((ry * 32'sd64) >>> 8);
            ex = nx; ey = ny; vx = nvx; vy = nvy;
            @(posedge clk); #1;
            chk(est_x === ex[15:0] && est_y === ey[15:0] && vel_x === vx[15:0] && vel_y === vy[15:0], "step");
        end
        $display("RESULT ab_tracker PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        $finish;
    end
endmodule

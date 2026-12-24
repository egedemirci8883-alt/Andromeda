`timescale 1ns/1ps
module tb_iq_mag;
    reg clk = 0, rst = 1, valid_in = 0;
    reg signed [15:0] i_in = 0, q_in = 0;
    wire valid_out;
    wire [15:0] mag_out;
    integer pass_cnt = 0, fail_cnt = 0, k;
    reg [16:0] ai, aq, mx, mn;
    reg [17:0] est;
    reg [15:0] exp_m;

    iq_mag dut(.clk(clk), .rst(rst), .valid_in(valid_in), .i_in(i_in), .q_in(q_in), .valid_out(valid_out), .mag_out(mag_out));
    always #5 clk = ~clk;

    task chk(input cond, input [255:0] msg);
        if (cond) pass_cnt = pass_cnt + 1;
        else begin fail_cnt = fail_cnt + 1; $display("FAIL iq_mag: %0s got=%0d", msg, mag_out); end
    endtask

    initial begin
        @(negedge clk); rst = 1; @(posedge clk); #1;
        chk(valid_out === 1'b0 && mag_out === 16'd0, "reset");
        @(negedge clk); rst = 0; valid_in = 1;

        i_in = 16'sd3000; q_in = 16'sd4000; @(posedge clk); #1; chk(mag_out === 16'd5125, "3_4");
        @(negedge clk); i_in = -16'sd32768; q_in = -16'sd32768; @(posedge clk); #1; chk(mag_out === 16'd45056, "min_min");
        @(negedge clk); i_in = -16'sd32768; q_in = 16'sd0; @(posedge clk); #1; chk(mag_out === 16'd32768, "min_zero");
        @(negedge clk); i_in = 16'sd0; q_in = 16'sd0; @(posedge clk); #1; chk(mag_out === 16'd0, "zero");

        for (k = 0; k < 30; k = k + 1) begin
            @(negedge clk);
            i_in = (k * 2311) - 32000;
            q_in = (k * 3191) - 30000;
            ai = i_in[15] ? (~{i_in[15], i_in} + 17'd1) : {1'b0, i_in};
            aq = q_in[15] ? (~{q_in[15], q_in} + 17'd1) : {1'b0, q_in};
            mx = (ai >= aq) ? ai : aq;
            mn = (ai >= aq) ? aq : ai;
            est = mx + (mn >> 2) + (mn >> 3);
            exp_m = (est > 18'd65535) ? 16'hFFFF : est[15:0];
            @(posedge clk); #1;
            chk(valid_out === 1'b1 && mag_out === exp_m, "rand_iq");
        end
        $display("RESULT iq_mag PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        $finish;
    end
endmodule

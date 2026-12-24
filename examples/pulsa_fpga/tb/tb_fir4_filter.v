`timescale 1ns/1ps
module tb_fir4_filter;
    reg clk = 0, rst = 1, valid_in = 0;
    reg signed [15:0] x_in = 0, c0 = 0, c1 = 0, c2 = 0, c3 = 0;
    wire valid_out;
    wire signed [15:0] y_out;
    integer pass_cnt = 0, fail_cnt = 0, i;
    reg signed [15:0] d0, d1, d2, xv;
    reg signed [63:0] mac, sc;
    reg signed [15:0] exp_y;

    fir4_filter dut(.clk(clk), .rst(rst), .valid_in(valid_in), .x_in(x_in), .c0(c0), .c1(c1), .c2(c2), .c3(c3), .valid_out(valid_out), .y_out(y_out));
    always #5 clk = ~clk;

    task chk(input cond, input [255:0] msg);
        if (cond) pass_cnt = pass_cnt + 1;
        else begin fail_cnt = fail_cnt + 1; $display("FAIL fir4: %0s got=%0d", msg, y_out); end
    endtask

    initial begin
        @(negedge clk); rst = 1; @(posedge clk); #1;
        chk(valid_out === 1'b0 && y_out === 16'sd0, "reset");
        @(negedge clk); rst = 0;

        // Impulse response with Q8 coeffs [256, 128, -64, 32]
        c0 = 16'sd256; c1 = 16'sd128; c2 = -16'sd64; c3 = 16'sd32;
        valid_in = 1; x_in = 16'sd1000; @(posedge clk); #1; chk(valid_out === 1'b1 && y_out === 16'sd1000, "imp0");
        @(negedge clk); x_in = 0; @(posedge clk); #1; chk(y_out === 16'sd500, "imp1");
        @(negedge clk); @(posedge clk); #1; chk(y_out === -16'sd250, "imp2");
        @(negedge clk); @(posedge clk); #1; chk(y_out === 16'sd125, "imp3");
        @(negedge clk); @(posedge clk); #1; chk(y_out === 16'sd0, "imp4");

        // Positive and negative saturation
        @(negedge clk); c0 = 16'sd512; c1 = 16'sd512; c2 = 0; c3 = 0; x_in = 16'sd30000; @(posedge clk); #1;
        chk(y_out === 16'sd32767, "sat_pos");
        @(negedge clk); rst = 1; @(posedge clk); #1; @(negedge clk); rst = 0;
        x_in = -16'sd30000; @(posedge clk); #1;
        chk(y_out === -16'sd32768, "sat_neg");

        // 30 deterministic vectors
        @(negedge clk); rst = 1; valid_in = 0; @(posedge clk); #1; @(negedge clk); rst = 0; valid_in = 0;
        c0 = 16'sd180; c1 = -16'sd90; c2 = 16'sd45; c3 = -16'sd20;
        d0 = 0; d1 = 0; d2 = 0;
        for (i = 0; i < 30; i = i + 1) begin
            @(negedge clk);
            valid_in = 1;
            xv = (i * 1777) - 12000;
            x_in = xv;
            mac = ($signed(xv)*$signed(c0)) + ($signed(d0)*$signed(c1)) + ($signed(d1)*$signed(c2)) + ($signed(d2)*$signed(c3));
            sc = mac >>> 8;
            if (sc > 32767) exp_y = 16'sd32767;
            else if (sc < -32768) exp_y = -16'sd32768;
            else exp_y = sc[15:0];
            d2 = d1; d1 = d0; d0 = xv;
            @(posedge clk); #1;
            chk(y_out === exp_y, "rand_fir");
        end
        $display("RESULT fir4_filter PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        $finish;
    end
endmodule

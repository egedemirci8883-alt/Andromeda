`timescale 1ns/1ps
module tb_sat_mac;
    reg clk = 0, rst = 1, valid_in = 0, clear_acc = 0;
    reg signed [15:0] a = 0, b = 0;
    wire valid_out, overflow;
    wire signed [31:0] acc;
    integer pass_cnt = 0, fail_cnt = 0, i;
    reg signed [63:0] ref_acc;
    reg ref_ovf;
    reg signed [15:0] ra, rb;
    reg rclr;

    sat_mac dut(.clk(clk), .rst(rst), .valid_in(valid_in), .clear_acc(clear_acc), .a(a), .b(b), .valid_out(valid_out), .acc(acc), .overflow(overflow));
    always #5 clk = ~clk;

    task chk(input cond, input [255:0] msg);
        if (cond) pass_cnt = pass_cnt + 1;
        else begin fail_cnt = fail_cnt + 1; $display("FAIL sat_mac: %0s", msg); end
    endtask

    initial begin
        @(negedge clk); rst = 1; @(posedge clk); #1;
        chk(valid_out === 1'b0 && acc === 32'sd0 && overflow === 1'b0, "reset");
        @(negedge clk); rst = 0;

        // Basic MAC + clear
        valid_in = 1; clear_acc = 1; a = 16'sd100; b = 16'sd200; @(posedge clk); #1;
        chk(valid_out === 1'b1 && acc === 32'sd20000 && overflow === 1'b0, "basic1");
        @(negedge clk); clear_acc = 0; a = -16'sd50; b = 16'sd40; @(posedge clk); #1;
        chk(acc === 32'sd18000 && overflow === 1'b0, "basic2");

        // Positive saturation
        @(negedge clk); clear_acc = 1; a = 16'sd32767; b = 16'sd32767; @(posedge clk); #1;
        chk(acc === 32'sd1073676289 && overflow === 1'b0, "pos1");
        @(negedge clk); clear_acc = 0; @(posedge clk); #1;
        chk(acc === 32'sd2147352578 && overflow === 1'b0, "pos2");
        @(negedge clk); @(posedge clk); #1;
        chk(acc === 32'sh7FFF_FFFF && overflow === 1'b1, "pos_sat");

        // Negative saturation
        @(negedge clk); clear_acc = 1; a = -16'sd32768; b = 16'sd32767; @(posedge clk); #1;
        chk(acc === -32'sd1073709056 && overflow === 1'b0, "neg1");
        @(negedge clk); clear_acc = 0; @(posedge clk); #1;
        chk(acc === -32'sd2147418112 && overflow === 1'b0, "neg2");
        @(negedge clk); @(posedge clk); #1;
        chk(acc === 32'sh8000_0000 && overflow === 1'b1, "neg_sat");

        // Valid_in = 0 holds acc
        @(negedge clk); valid_in = 0; @(posedge clk); #1;
        chk(valid_out === 1'b0 && acc === 32'sh8000_0000, "hold");

        // 40 deterministic pseudo-random vectors
        ref_acc = 0;
        for (i = 0; i < 40; i = i + 1) begin
            @(negedge clk);
            valid_in = 1;
            rclr = (i % 7 == 0) ? 1'b1 : 1'b0;
            ra = ((i * 4517) - 20000);
            rb = ((i * 7919) - 15000);
            clear_acc = rclr; a = ra; b = rb;
            ref_acc = (rclr ? 64'sd0 : ref_acc) + ($signed(ra) * $signed(rb));
            if (ref_acc > 64'sd2147483647) begin ref_acc = 64'sd2147483647; ref_ovf = 1'b1; end
            else if (ref_acc < -64'sd2147483648) begin ref_acc = -64'sd2147483648; ref_ovf = 1'b1; end
            else ref_ovf = 1'b0;
            @(posedge clk); #1;
            chk(acc === ref_acc[31:0] && overflow === ref_ovf, "rand_mac");
        end
        $display("RESULT sat_mac PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        $finish;
    end
endmodule

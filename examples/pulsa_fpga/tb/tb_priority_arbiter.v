`timescale 1ns/1ps
module tb_priority_arbiter;
    reg clk = 0, rst = 1, valid_in = 0;
    reg [3:0] ch_valid = 0;
    reg [15:0] s0 = 0, s1 = 0, s2 = 0, s3 = 0;
    wire valid_out, any_valid;
    wire [1:0] best_id;
    wire [15:0] best_score;
    integer pass_cnt = 0, fail_cnt = 0;

    priority_arbiter dut(.clk(clk), .rst(rst), .valid_in(valid_in), .ch_valid(ch_valid),
                         .score0(s0), .score1(s1), .score2(s2), .score3(s3),
                         .valid_out(valid_out), .any_valid(any_valid), .best_id(best_id), .best_score(best_score));
    always #5 clk = ~clk;

    task chk(input cond, input [255:0] msg);
        if (cond) pass_cnt = pass_cnt + 1;
        else begin fail_cnt = fail_cnt + 1; $display("FAIL arb: %0s any=%b id=%0d sc=%0d", msg, any_valid, best_id, best_score); end
    endtask

    initial begin
        @(negedge clk); rst = 1; @(posedge clk); #1;
        chk(valid_out === 1'b0 && any_valid === 1'b0, "reset");
        @(negedge clk); rst = 0; valid_in = 1;

        ch_valid = 4'b0000; s0 = 999; s1 = 888; s2 = 777; s3 = 666; @(posedge clk); #1;
        chk(valid_out === 1'b1 && any_valid === 1'b0 && best_id === 2'd0 && best_score === 16'd0, "none");

        @(negedge clk); ch_valid = 4'b1111; s0 = 100; s1 = 500; s2 = 300; s3 = 200; @(posedge clk); #1;
        chk(any_valid === 1'b1 && best_id === 2'd1 && best_score === 16'd500, "ch1_max");

        @(negedge clk); ch_valid = 4'b1010; s0 = 65535; s1 = 400; s2 = 65535; s3 = 900; @(posedge clk); #1;
        chk(any_valid === 1'b1 && best_id === 2'd3 && best_score === 16'd900, "mask_ign");

        // Tie breaking: lowest index wins
        @(negedge clk); ch_valid = 4'b1111; s0 = 700; s1 = 700; s2 = 700; s3 = 700; @(posedge clk); #1;
        chk(best_id === 2'd0 && best_score === 16'd700, "tie_all");

        @(negedge clk); ch_valid = 4'b1100; s0 = 999; s1 = 999; s2 = 850; s3 = 850; @(posedge clk); #1;
        chk(best_id === 2'd2 && best_score === 16'd850, "tie_2_3");

        @(negedge clk); ch_valid = 4'b1001; s0 = 123; s3 = 124; @(posedge clk); #1;
        chk(best_id === 2'd3 && best_score === 16'd124, "ch3_win");

        $display("RESULT priority_arbiter PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        $finish;
    end
endmodule

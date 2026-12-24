`timescale 1ns/1ps
module tb_cfar_detect;
    reg clk = 0, rst = 1, valid_in = 0;
    reg [15:0] cell_in = 0, min_thresh = 16'd50;
    reg [7:0] alpha_q4 = 8'd32; // 2.0x
    wire valid_out, detect;
    wire [15:0] cut_mag, threshold;
    integer pass_cnt = 0, fail_cnt = 0, i;

    cfar_detect dut(.clk(clk), .rst(rst), .valid_in(valid_in), .cell_in(cell_in), .alpha_q4(alpha_q4), .min_thresh(min_thresh),
                    .valid_out(valid_out), .detect(detect), .cut_mag(cut_mag), .threshold(threshold));
    always #5 clk = ~clk;

    task chk(input cond, input [255:0] msg);
        if (cond) pass_cnt = pass_cnt + 1;
        else begin fail_cnt = fail_cnt + 1; $display("FAIL cfar: %0s v=%b det=%b cut=%0d thr=%0d", msg, valid_out, detect, cut_mag, threshold); end
    endtask

    initial begin
        @(negedge clk); rst = 1; valid_in = 0; @(posedge clk); #1;
        chk(valid_out === 1'b0 && detect === 1'b0, "reset");
        @(negedge clk); rst = 0; valid_in = 0;

        // 10 warm-up samples: samples 1..5=100, sample 6=500 (peak), samples 7..10=100
        for (i = 1; i <= 10; i = i + 1) begin
            @(negedge clk);
            valid_in = 1;
            cell_in = (i == 6) ? 16'd500 : 16'd100;
            @(posedge clk); #1;
            chk(valid_out === 1'b0 && detect === 1'b0, "warmup");
        end
        // 11th sample=100 -> CUT is sample 6 (500), ref avg=100, thr=200 -> DETECT!
        @(negedge clk); cell_in = 16'd100; @(posedge clk); #1;
        chk(valid_out === 1'b1 && detect === 1'b1 && cut_mag === 16'd500 && threshold === 16'd200, "peak_detect");

        // 12th sample=100 -> CUT is sample 7 (100), peak is in guard cell w6 -> ref avg STILL 100, thr=200 -> NO detect!
        @(negedge clk); cell_in = 16'd100; @(posedge clk); #1;
        chk(valid_out === 1'b1 && detect === 1'b0 && cut_mag === 16'd100 && threshold === 16'd200, "guard_clean");

        // 13th sample=100 -> peak now in ref cell w7 -> ref_sum = 7*100+500 = 1200, avg=150, thr=300
        @(negedge clk); cell_in = 16'd100; @(posedge clk); #1;
        chk(valid_out === 1'b1 && detect === 1'b0 && threshold === 16'd300, "ref_raised");

        // min_thresh floor test with zero noise
        @(negedge clk); rst = 1; @(posedge clk); #1; @(negedge clk); rst = 0;
        min_thresh = 16'd80; alpha_q4 = 8'd32;
        for (i = 1; i <= 11; i = i + 1) begin
            @(negedge clk); cell_in = (i == 6) ? 16'd70 : 16'd10; @(posedge clk); #1;
        end
        chk(valid_out === 1'b1 && threshold === 16'd80 && detect === 1'b0, "floor_block");

        @(negedge clk); valid_in = 0; @(posedge clk); #1;
        chk(valid_out === 1'b0 && detect === 1'b0, "idle");

        $display("RESULT cfar_detect PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        $finish;
    end
endmodule

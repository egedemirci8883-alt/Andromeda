`timescale 1ns/1ps
module tb_crc16_ccitt;
    reg clk = 0, rst = 1, init = 0, valid_in = 0;
    reg [7:0] data_in = 0;
    wire [15:0] crc_out;
    integer pass_cnt = 0, fail_cnt = 0, i;
    reg [7:0] vec [0:8];

    crc16_ccitt dut(.clk(clk), .rst(rst), .init(init), .valid_in(valid_in), .data_in(data_in), .crc_out(crc_out));
    always #5 clk = ~clk;

    task chk(input cond, input [255:0] msg);
        if (cond) pass_cnt = pass_cnt + 1;
        else begin fail_cnt = fail_cnt + 1; $display("FAIL crc16: %0s got=%04h", msg, crc_out); end
    endtask

    initial begin
        vec[0]=8'h31; vec[1]=8'h32; vec[2]=8'h33; vec[3]=8'h34; vec[4]=8'h35;
        vec[5]=8'h36; vec[6]=8'h37; vec[7]=8'h38; vec[8]=8'h39;
        @(negedge clk); rst = 1; @(posedge clk); #1;
        chk(crc_out === 16'hFFFF, "reset");
        @(negedge clk); rst = 0;

        for (i = 0; i < 9; i = i + 1) begin
            @(negedge clk);
            init = (i == 0) ? 1'b1 : 1'b0;
            valid_in = 1'b1;
            data_in = vec[i];
            @(posedge clk); #1;
        end
        chk(crc_out === 16'h29B1, "std_123456789");

        // Re-init without valid_in resets to FFFF
        @(negedge clk); init = 1'b1; valid_in = 1'b0; @(posedge clk); #1;
        chk(crc_out === 16'hFFFF, "reinit");

        // Second pass with init=0 on first byte after reinit
        for (i = 0; i < 9; i = i + 1) begin
            @(negedge clk); init = 1'b0; valid_in = 1'b1; data_in = vec[i]; @(posedge clk); #1;
        end
        chk(crc_out === 16'h29B1, "second_pass");

        $display("RESULT crc16_ccitt PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        $finish;
    end
endmodule

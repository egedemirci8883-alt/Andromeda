`timescale 1ns/1ps
module tb_sync_fifo;
    reg clk = 0, rst = 1, wr_en = 0, rd_en = 0;
    reg [15:0] wr_data = 0;
    wire [15:0] rd_data;
    wire rd_valid, full, empty;
    wire [4:0] count;
    integer pass_cnt = 0, fail_cnt = 0, i;

    sync_fifo #(.WIDTH(16), .DEPTH(16)) dut(
        .clk(clk), .rst(rst), .wr_en(wr_en), .wr_data(wr_data),
        .rd_en(rd_en), .rd_data(rd_data), .rd_valid(rd_valid),
        .full(full), .empty(empty), .count(count)
    );
    always #5 clk = ~clk;

    task chk(input cond, input [255:0] msg);
        if (cond) pass_cnt = pass_cnt + 1;
        else begin fail_cnt = fail_cnt + 1; $display("FAIL fifo: %0s cnt=%0d full=%b empty=%b rv=%b rd=%0d", msg, count, full, empty, rd_valid, rd_data); end
    endtask

    initial begin
        @(negedge clk); rst = 1; @(posedge clk); #1;
        chk(empty === 1'b1 && full === 1'b0 && count === 5'd0 && rd_valid === 1'b0, "reset");
        @(negedge clk); rst = 0;

        // Read when empty -> rd_valid=0
        rd_en = 1; @(posedge clk); #1; chk(rd_valid === 1'b0 && empty === 1'b1, "empty_rd");
        @(negedge clk); rd_en = 0;

        // Fill all 16 slots
        for (i = 0; i < 16; i = i + 1) begin
            @(negedge clk); wr_en = 1; wr_data = 16'd100 + i; @(posedge clk); #1;
            chk(count === (i + 1), "fill_cnt");
        end
        chk(full === 1'b1 && empty === 1'b0, "is_full");

        // Overflow write ignored
        @(negedge clk); wr_en = 1; wr_data = 16'd999; @(posedge clk); #1;
        chk(full === 1'b1 && count === 5'd16, "ovf_ign");

        // Simultaneous read + write while FULL
        @(negedge clk); wr_en = 1; rd_en = 1; wr_data = 16'd200; @(posedge clk); #1;
        chk(full === 1'b1 && count === 5'd16 && rd_valid === 1'b1 && rd_data === 16'd100, "sim_full");

        // Drain all 16 items: expect 101..115 then 200
        @(negedge clk); wr_en = 0; rd_en = 1;
        for (i = 1; i <= 15; i = i + 1) begin
            @(posedge clk); #1;
            chk(rd_valid === 1'b1 && rd_data === (16'd100 + i), "drain_seq");
            @(negedge clk);
        end
        @(posedge clk); #1;
        chk(rd_valid === 1'b1 && rd_data === 16'd200 && empty === 1'b1 && count === 5'd0, "drain_last");

        $display("RESULT sync_fifo PASS=%0d FAIL=%0d", pass_cnt, fail_cnt);
        $finish;
    end
endmodule
